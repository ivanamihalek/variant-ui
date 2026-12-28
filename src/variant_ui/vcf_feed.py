"""Writes a VCF to standard output, with the lines that crash htslib made harmless.

cyvcf2 crashes the whole process, instead of raising an exception, on a record line without a tab, such as an empty
line. It also silently wraps positions that do not fit into 32 bits, and takes a line cut short for a record if it is
the first one on a contig missing from the header. Such lines are replaced here with one that
cyvcf2 rejects cleanly, so the number of lines stays the same. Empty lines at the end of the file are dropped.

This runs as a process of its own, so that it cannot deadlock with cyvcf2 reading the other end of the pipe.
"""

import gzip
import re
import sys
import zlib
from pathlib import Path
from typing import BinaryIO

# contig, position, ID, REF, ALT, QUAL and FILTER, followed by the start of INFO
ACCEPTABLE = re.compile(rb"[^\t]+\t\d{1,9}\t[^\t]*\t[^\t]+\t[^\t]+\t[^\t]*\t[^\t]*\t")
REJECTED_LINE = b"malformed,line\t\n"


def feed(path: Path, output: BinaryIO) -> None:
    opener = gzip.open if path.name.endswith(".gz") else open
    blank_count = 0
    in_header = True
    with opener(path, "rb") as handle:
        for line in handle:
            if in_header:
                output.write(line)
                in_header = not line.startswith(b"#CHROM")
            elif not line.strip():
                blank_count += 1
            else:
                if blank_count:
                    output.write(REJECTED_LINE * blank_count)
                    blank_count = 0
                output.write(line if ACCEPTABLE.match(line) else REJECTED_LINE)
    output.flush()


def main() -> int:
    try:
        feed(Path(sys.argv[1]), sys.stdout.buffer)
    except BrokenPipeError:
        # the reader has stopped early; without this Python complains when it flushes at exit
        sys.stderr.close()
        return 1
    except (OSError, EOFError, zlib.error) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
