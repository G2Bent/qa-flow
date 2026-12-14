## Playwright execution-design scope

- Related functional cases:
- Pages / modules:
- Target user path:
- Key risks:
- Default execution profile: `full`

## Test data setup

- API seeding / fixed fixture / no seeding needed

## Cleanup

- API cleanup / backend cleanup / no cleanup needed

## Supporting API assertions

- Needed:
- Which key fields to assert:

## Playwright execution checklist

| Scenario ID | Source functional case | Page / module | Scenario | Data setup | Page assertions | Supporting API assertions | Cleanup | Why automate | profile_tags |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

Writing rules:

- `Source functional case`: must reference a reviewed functional case id
- `Page / module`: the page entry point or module scope
- `Scenario`: describe the user path, not a control name
- `Page assertions`: the visible outcome, interaction result or state change
- `Supporting API assertions`: only when a key field decides whether the requirement holds
- `Why automate`: why this deserves a Playwright case
- `profile_tags`: a combination of `quick / full / release`; every completion-grade automation must include `full`

## Scenarios that stay out of Playwright, and why

-

## Profiles

- `quick`: explicit opt-in fast feedback
- `full`: the default completion-grade run
- `release`: `full` plus manual checks before shipping
