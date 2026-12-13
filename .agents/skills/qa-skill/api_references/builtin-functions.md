# HttpRunner Built-In Functions

Use this reference when authoring HttpRunner YAML that calls `${...}` expressions and you want to avoid inventing custom plugin functions for behavior already provided by `hrp`.

## Supported Built-In Functions

The current built-in function table in `hrp` exposes these names:

| Name                     | Alias | Signature                                                               | Typical Use                             |
|--------------------------|-------|-------------------------------------------------------------------------|-----------------------------------------|
| `get_timestamp`          | none  | `get_timestamp() -> int64`                                              | Current Unix timestamp in milliseconds  |
| `sleep`                  | none  | `sleep(nSecs int)`                                                      | Pause execution for whole seconds       |
| `gen_random_string`      | none  | `gen_random_string(n int) -> string`                                    | Random alphanumeric string              |
| `max`                    | none  | `max(a float64, b float64) -> float64`                                  | Numeric max helper                      |
| `md5`                    | none  | `md5(str string) -> string`                                             | MD5 hex digest                          |
| `parameterize`           | `P`   | `parameterize(path string) -> []map[string]interface{}`                 | Load CSV rows for `config.parameters`   |
| `environ`                | `ENV` | `environ(key string) -> string`                                         | Read an OS environment variable         |
| `load_ws_message`        | none  | `load_ws_message(path string) -> []byte`                                | Load a file as WebSocket binary payload |
| `multipart_encoder`      | none  | `multipart_encoder(formMap map[string]interface{}) -> *TFormDataWriter` | Build multipart form payload manually   |
| `multipart_content_type` | none  | `multipart_content_type(writer *TFormDataWriter) -> string`             | Get the multipart boundary header value |

## Function Notes and Examples

### `get_timestamp`

- Returns the current Unix timestamp in milliseconds, not seconds.
- Useful for request bodies, query params, or unique IDs.

Example:

```yaml
variables:
  req_time: ${get_timestamp()}
```

### `sleep`

- Accepts one integer argument.
- Unit is seconds.
- It blocks the current test execution and does not return a useful value for later assertions.

Example:

```yaml
setup_hooks:
  - ${sleep(1)}
```

### `gen_random_string`

- Accepts one integer argument.
- Generates a random string using `[a-zA-Z0-9]`.
- Good for idempotency keys, temporary names, or payload noise.

Example:

```yaml
variables:
  order_ref: ${gen_random_string(12)}
```

### `max`

- Uses Go `math.Max`, so the runtime expects two numeric inputs.
- Commonly used together with variables such as `${max($a, $b)}`.

Example:

```yaml
variables:
  timeout_secs: ${max($default_timeout, $env_timeout)}
```

### `md5`

- Accepts one string and returns the lowercase hexadecimal MD5 digest.
- Use it only when the API contract explicitly needs MD5.

Example:

```yaml
variables:
  signature: ${md5($raw_payload)}
```

### `parameterize` / `P`

- Both names call the same built-in loader.
- Reads a CSV file and returns a row list keyed by the first header row.
- This is intended for `config.parameters`, not for arbitrary request-time loops inside a step.
- The loader reads plain CSV only. It does not support JSON, YAML, or Excel sources.
- File read or CSV parse failure exits the process instead of returning a recoverable YAML-level error, so paths must be valid.

Example:

```yaml
config:
  parameters:
    username-password: ${parameterize($file)}
  variables:
    file: examples/hrp/account.csv
```

### `environ` / `ENV`

- Both names call `os.Getenv`.
- It returns an empty string when the environment variable is missing.
- Prefer it for secrets or machine-local overrides that should not be committed into YAML.

Example:

```yaml
config:
  variables:
    username: ${ENV(USERNAME)}
```

### `load_ws_message`

- Reads a file and returns raw bytes.
- This is used for WebSocket binary messages, not standard HTTP request bodies.
- File read failure exits the process.

Example:

```yaml
- name: write and read binary file
  websocket:
    type: wr
    url: $ws_url
    binary_message: ${load_ws_message($file)}
```

### `multipart_encoder`

- Builds a multipart payload object from a form map.
- Intended for lower-level multipart control when the simpler `upload:` syntax is not enough.
- Supports raw text fields and file fields.
- File values must start with `@`, for example `@"./test.env"` or `@./test.env`.
- Optional per-part modifiers are parsed from the same string:
  - `;type=text/plain`
  - `;filename=custom-name.txt`

Example:

```yaml
variables:
  file_path: "test.env"
  m_encoder: ${multipart_encoder(file=$file_path)}
request:
  method: POST
  url: /post
  headers:
    Content-Type: ${multipart_content_type($m_encoder)}
  data: $m_encoder
```

### `multipart_content_type`

- Accepts the writer returned by `multipart_encoder`.
- Returns the full `Content-Type` header value with boundary included.
- Use it together with `multipart_encoder`; calling it on anything else will not work.

Example:

```yaml
headers:
  Content-Type: ${multipart_content_type($m_encoder)}
```

## Authoring Guidance for This Skill

- Prefer built-in functions before proposing new debugtalk/plugin helpers.
- Prefer `upload:` over `multipart_encoder` unless the case needs custom part content type, custom filename, or mixed text/file part control.
- Prefer `ENV` in examples because it is shorter and already used in upstream examples.
- Prefer `parameterize` in prose because it is more descriptive than `P`.
- Do not assume more built-ins exist than the names listed above. If the suite needs extra logic, add or reuse plugin/debugtalk functions deliberately.