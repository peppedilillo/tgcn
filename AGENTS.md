Guidelines:
* We value elegance, mantainability and simplicity greatly.
* Strive for self-documenting code but when a code block is not 
  self-explainatory, use a short comment to explain it's purpose.
* Always use a simple and clear language. If you can't explain your solution in 
  simple  terms, it's likely that it can be improved. Avoid jargon unless truly 
  needed.
* It's ok to use an informal tone in comments.
* Format docstrings in google style.
* Keep tests focused. Each test should ideally stress one system behaviour.
* Test serves the double purpose of documentation. Good tests show what a
  function does.
* Do not test against prompts content, nor the model settings: we are actively 
  experimenting with these and they should be expected to change.
* Target 80 columns width for docstrings and long strings, 120 columns for code.
* Do not waste token on linter formatting. I will run these myself.
* For now, do not add natural language paragraphs to the README. 
  Code blocks and sections are enough.
* Commit only when asked to, with meaningful subject-body messages.
  Commit messages should stay small (up to one short paragraph).
* When you commit yourself, commit as codex.
* Documents in the `benchmarks/references` directory are references and
  implementation details are out of their scope.
* Do not waste tokens on .ipynb notebooks. We are working with paired .py
  jupytext notebook to avoid this.
* The main subpackage is `gcn_circular_parser`. It should not import from any
  other subpackage.
* Subpackage names should be considered unstable. We should make thing easy to
  to a future rename: use relative imports to import internally to a package.
* Instructions for a LLM belong to the prompt. Schema descriptions are not 
  for instructions.