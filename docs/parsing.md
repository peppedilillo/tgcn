# Parsing from scratch

[`Parser`](parsing.md#tgcn.Parser) turns a
[`Circular`](circulars.md#tgcn.Circular) into structured data
according to an optional `Configuration`. Its `parse` method returns an 
[`TypedCircular`](typed-circulars.md#tgcn.TypedCircular) object wrapping the extracted
[claims](claims.md) and providing methods to import and export parsed data.

Running the parser requires either setting the `LLM_API_KEY` environment 
variable to your provider API key or passing the API key directly to `Parser`. 
In this example, we assume `LLM_API_KEY` is already set and run the parsing 
pipeline:

```python
from tgcn import Circular, Configuration, Parser

debug = []
configuration = Configuration.load("config.json")
circular = Circular.from_web(44430)
parser = Parser(configuration=configuration)
tcircular = parser.parse(circular, on_call=debug.append)
tcircular
```

::: tgcn.Parser
    options:
      show_root_heading: true
      heading_level: 2

::: tgcn.llm.Meta
    options:
      show_root_heading: true
      heading_level: 3

## Writing a configuration file

A `Configuration` controls the provider connections, models, and request
parameters used by the parser. Each stage—`lines`, `quantities`, and
`claims`—has an ordered list of attempts. If an attempt fails, the parser
tries the next until one succeeds or none remain. You can load a
configuration from a JSON file or use the bundled default.

This is an example configuration JSON file:

```json
{
  "api_urls": {
      "responses": "https://openrouter.ai/api/v1",
      "decisions": "https://openrouter.ai/api/alpha/decisions"
  },
  "lines": [
    {
      "api": "decisions",
      "model": "typesafe/jev-1.13",
      "parameters": {}
    }
  ],
  "quantities": [
    {
      "api": "responses",
      "model": "openai/gpt-6-luna",
      "parameters": {
        "max_output_tokens": 16384,
        "reasoning": {
          "effort": "medium"
        }
      }
    },
    {
      "api": "responses",
      "model": "openai/gpt-6.1-sol",
      "parameters": {
        "max_output_tokens": 16384,
        "reasoning": {
          "effort": "high"
        }
      }
    }
  ],
  "claims": [
    {
      "api": "responses",
      "model": "openai/gpt-6-luna",
      "parameters": {
        "max_output_tokens": 16384,
        "reasoning": {
          "effort": "medium"
        }
      }
    }
  ]
}
```

This configuration sends all requests through OpenRouter. Each attempt's
`api` selects a URL from `api_urls`: an API root for Responses, or a full
endpoint for Decisions. There are three stages:

- `lines` labels the circular's lines, such as text and tables. It calls 
  `typesafe/jev-1.13` through the Decisions API.
- `quantities` extracts measurements, such as times and fluxes. It first tries
  `openai/gpt-6-luna` with medium reasoning effort. If that fails, it tries
  `openai/gpt-6.1-sol` with high reasoning effort.
- `claims` identifies what the circular says about its subjects, using
  `openai/gpt-6-luna` with medium reasoning effort with no retry fallback.

The Decisions API is supported only for `lines`. All stages can use a 
Responses API.

The `parameters` field holds extra options sent to the provider. An empty
`{}` adds no options. In this example, `max_output_tokens` limits the
model's output and `reasoning.effort` sets its reasoning effort. Supported
options depend on the provider and model.


::: tgcn.Configuration
    options:
      show_root_heading: true
      heading_level: 2

::: tgcn.config.Api
    options:
      show_root_heading: true
      heading_level: 2
