# HttpRunner Built-In Validators

Use this reference when writing `validate` blocks in HttpRunner YAML.

## Validation Shape

```yaml
validate:
  - eq: ["status_code", 200]
  - eq: ["body.data.id", "${rule_id}"]
  - contains: ["body.data.items[].id", "${rule_id}"]
```

Rules:

- The first item is the assertion name, such as `eq` or `contains`
- The first value inside the array is the `check` expression
- The second value is the expected value
- The `check` side usually uses JMESPath against the response object
- Expected values can use variables and function expressions that HttpRunner can parse

When the JMESPath contains brackets, wildcard syntax, or quoted keys, keep it in quotes.

## Supported Built-In Assertions

| YAML assert | Aliases | Meaning |
| --- | --- | --- |
| `eq` | `equals`, `equal` | equal by value |
| `ne` | `not_equal` | not equal |
| `lt` | `less_than` | actual < expected |
| `le` | `less_or_equals` | actual <= expected |
| `gt` | `greater_than` | actual > expected |
| `ge` | `greater_or_equals` | actual >= expected |
| `contains` | none | actual contains expected |
| `contained_by` | none | expected contains actual |
| `startswith` | none | actual starts with expected |
| `endswith` | none | actual ends with expected |
| `equal_fold` | none | case-insensitive string equality |
| `regex_match` | none | regex matches actual |
| `str_eq` | `string_equals` | compare after both sides are stringified |
| `type_match` | none | runtime type matches expected sample value |
| `len_eq` | `length_equals`, `length_equal` | len(actual) == expected |
| `len_lt` | `count_lt`, `length_less_than` | len(actual) < expected |
| `len_le` | `count_le`, `length_less_or_equals` | len(actual) <= expected |
| `len_gt` | `count_gt`, `length_greater_than` | len(actual) > expected |
| `len_ge` | `count_ge`, `length_greater_or_equals` | len(actual) >= expected |

## Authoring Guidance

- Do not stop at `exists`; assert the business rule that matters
- Prefer `contains` for list membership checks
- Prefer `len_*` assertions for collection size expectations
- Prefer `regex_match` when names or IDs are generated dynamically
