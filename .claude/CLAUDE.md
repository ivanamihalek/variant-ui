# Output for human consumption rules
* When printing or outputting floats for human consumption 
 (documentation, logging output, or statistics files; in SVG text, p-values, and axis ticks) format to two digital places,
using exponential notation where it makes sense (e.g. in log and documentation, but not in axis tick marks).

# Python formatting
* Format the Python function calls and definitions, list and dictionary definitions etc. with all arguments aligned  
horizontally on a single line, rather than stacking them vertically one per line. 
* Wrap argument lists that do not fit within the 120-character limit, aligning continuation lines with the first
  argument after the opening parenthesis (PEP 8 visual indentation). Use a single line whenever it fits.
* Define log, error, and exception message strings in its own line before passing them as arguments.
* If a dictionary needs to be passed as an argument, define it outside the function call.
* Do not leave a single opening or closing bracket in a line
* Use f-strings for string formatting and interpolation. Do not use modulo operator (%) or `.format()`. 
* Use `typing` module for type hints wherever possible
* Place dependencies before the functions that call them.

# Testing rules
Do not run the full test suite unless specifically asked. Test only the impacted files.

# Plan Mode Rules
When explicitly asked to create plan, or when in a plan mode, but not otherwise, read the file `.claude/plan_mode_rules.
md` 
