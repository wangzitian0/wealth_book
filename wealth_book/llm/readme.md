# llm

The one way out to a model: how text, pictures and files are sent, waiting and retry, failure kinds, token counts,
and the JSON of a reply. It holds no prompt and decides nothing about money. No other package imports `pydantic_ai`
or `infra2_sdk.llm`.

Import from `wealth_book.llm`:

| Name | What it gives |
|---|---|
| `complete` | one message in, the whole reply out |
| `stream` | chat: the reply as it arrives, with instructions, earlier turns and tools |
| `image_part`, `file_part` | a picture or a file as part of a message |
| `ModelCallFailed`, `ModelFailureKind` | the one error of a call: `kind`, `summary`, `retryable` |
| `bad_reply` | that error, for a reply that the caller cannot use |
| `json_objects` | every whole JSON object of a reply; a number with a fraction is a `Decimal` |
| `clean_user_text` | text of a person or of a file, safe to put in a prompt as data: no e-mail address, and of a long number only its last four |
| `token_meter` | the tokens of the `complete` calls inside a block |
| `load_model_client` | at process start; `False` means AI is off |
| `CallSite`, `Role`, `DecodingSpec`, `Tool`, `RunContext` | what a caller names |

- There is one provider. It is used only when `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY` and the model of the
  role (`LLM_LARGE_MODEL`, `LLM_SMALL_MODEL`, `LLM_MULTIMODAL_MODEL`) are set. Otherwise a call fails as
  `not_configured`, and the app runs without AI. No setting names a provider by default.
- An answer of "too many requests" makes `complete` wait about 5, 10, 20, 40 and 60 seconds, each up to twice as
  long, and ask again. `stream` does not wait.
- A reply that is empty, or cut by the token limit or the content filter, is `bad_reply` from `complete`.
- `decoding.timeout` bounds each read of the answer, so a long answer is not cut.
- A failed call adds one to `wealth_book.llm.call.failed` (call site, kind) and writes one log line. Neither holds
  prompt or reply text.
