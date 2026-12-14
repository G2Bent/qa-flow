# API test cases and execution design

Turns an API contract, a backend change or a data-correctness risk into a reviewable API test design, a field
coverage matrix and an HTTPRunner / Playwright automation mapping.

## When this applies

Any of these enters this path by default:

- a backend endpoint is added or changed
- validation logic changes
- aggregation results change
- a report endpoint changes
- a data-correctness defect is fixed

## Design goals

- the API test design is complete; smoke is no longer the baseline
- automation delivery covers every `must_automate` item
- the default execution profile is `full`
- `quick` is a fast-feedback subset, not a completion standard
- the output must land straight in executable assets and the close gate

## Hard rules

### 1. Design the complete API cases first, then organize automation

The order is fixed:

1. output the complete API test cases
2. output the complete `field_matrix`
3. output the automation file mapping
4. organize automation only after review passes
5. run `full` by default

### 2. Every key field enters the `field_matrix`

API testing is never written only per endpoint or per main flow.

Every key field records at least:

- `field_path`
- `data_type`
- `required`
- `nullable`
- `enum_or_format`
- `length_or_range`
- `default_or_fallback`
- `business_rule`
- `covered_by_api_case`
- `automation_type`
- `file`
- `locator`
- `status`

### 3. Required, type, enum, nullable and fallback are covered explicitly

Cover at least, as the real endpoint allows:

- a missing required field
- a wrong field type
- an illegal enum value
- the difference between `null` and a missing field
- whether an empty array / empty object is legal
- whether the fallback follows the convention
- length and range limits
- consistency between aggregates and line items

### 4. Error responses must have their structure validated

Checking only the status code is not enough.

Cover at least, as the real endpoint allows:

- `status_code`
- `meta.code`
- `meta.type`
- `meta.message`
- `errors[]`
- `errors[].field`
- `errors[].info`

### 5. The automation mapping must close the loop

Every case with `must_automate=true` must be able to trace to:

- the `field_matrix`
- an automation file
- a concrete step or test title

### 6. Profile rules

- `quick`
  - usable only on explicit request
  - fast feedback during development only
- `full`
  - the default profile
  - the standard execution basis after development
- `release`
  - `full` plus the required manual checks

## Output checklist

Confirm before finishing:

- the complete API test cases are produced
- the complete `field_matrix` is produced
- every functional case of any priority has an execution owner
- every key field is marked `covered / manual / blocked`
- every `blocked` has a reason
- every `must_automate` item maps to a file or a blocker
- the output no longer treats a smoke baseline as the completion standard
