Repair the given Python function by carefully reading the issue description, source code, and visible tests provided. Preserve the original function name and signature exactly. Your repair should be as minimal and targeted as possible to fix the reported issue without altering other expected behaviors. Pay close attention to domain-specific details mentioned in the issue, such as: 

- For text normalization tasks, apply Unicode NFC normalization and Unicode casefolding. When a `strip` parameter is present and enabled, trim surrounding whitespace accordingly. Remove only one occurrence of a specified prefix from the start of the string if present, without removing multiple occurrences or substrings elsewhere.

- For time-related tasks, if timestamps include timezones, convert them to UTC.

- For pagination tasks, ensure that queries beyond the dataset return empty results.

- For monetary calculations, use the `Decimal` type with rounding mode `ROUND_HALF_UP`.

- When combining settings in dictionaries, distinguish between explicit `None` values and missing keys.

- For numeric computations like moving averages, validate inputs thoroughly: reject non-positive window sizes and windows larger than the input length (including for empty inputs). Ensure correct range endpoints to include all valid windows.

After making the repair, verify your changes against the supplied test cases and edge conditions in the issue description. Return exactly one fenced Python code block with the full corrected function. Do not add tests, print statements, or explanatory text outside the code block.
