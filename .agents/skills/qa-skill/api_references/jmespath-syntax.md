# JMESPath Syntax Notes

Use this reference when writing `extract` expressions or response `validate` checks in HttpRunner YAML.

## Core Syntax

### Dot Access

Use dot notation to access nested object fields.

Examples:

```text
body.data.id
body.meta.error_code
```

### Quoted Keys

Use quoted identifiers when a key contains special characters such as `-` or `Content-Type`.

Examples:

```text
headers."Content-Type"
body.headers."user-agent"
```

### Array Index

Use `[index]` to access a single element in an array.

Examples:

```text
body.data.items[0]
body.data.items[-1]
```

### List Projection

Use `[*]` to project an expression onto every element of a list.

Examples:

```text
body.data.items[*].id
body.data.rules[*].name
```

### Flatten Projection

Use `[]` to flatten one list layer and then continue projecting.

Examples:

```text
body.data.items[].id
reservations[].instances[]
```

### Filter Projection

Use `[?expr]` to keep only elements that match a condition.

Examples:

```text
body.data.items[?active == `true`]
body.data.items[?priority > `10`].id
```

## Practical Guidance

- Use JMESPath, not JSONPath
- Quote the entire expression in YAML when it contains brackets, quotes, or wildcard syntax
- Prefer `body.data.items[].id` for list membership checks in this skill's examples
- Use quoted identifiers for header names and other keys with punctuation
- Use filters only when the business rule genuinely depends on selection logic

## YAML Examples

```yaml
extract:
  rule_id: "body.data.id"
  rule_ids: "body.data.rules[].id"

validate:
  - eq: ["body.data.id", "${rule_id}"]
  - contains: ["body.data.rules[].id", "${rule_id}"]
  - eq: ["headers.\"Content-Type\"", "application/json; charset=utf-8"]
```
