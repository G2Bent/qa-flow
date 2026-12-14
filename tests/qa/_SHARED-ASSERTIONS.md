# Shared assertions

> Applies to every domain. These assertions are not about one feature: they are the generic contract that **any
> form, list or toggle must satisfy**. You do not need a separate case per assertion — fold the matching assertion
> **into the expected result of an existing case**. Lint rule C12 checks that any case performing a save or submit
> asserts some feedback.
>
> Origin: a retrospective where Layer 1–4 assertions caught none of these shapes — Save that did nothing (no toast,
> no inline error, no disabled button), validation that existed but was never rendered, and a delete that never
> marked the form dirty so it could not be saved. None of those are logic bugs; they are **missing feedback
> contracts**.

## §1 A save or submit must produce explicit feedback

Any case that clicks Save or submits must land on one of these; **"nothing happened" is never acceptable**:

| Situation | What must be asserted |
| --- | --- |
| Save succeeded | success feedback appears (toast / banner clears / navigation), and a reload shows the new value |
| Validation blocked it | **an inline error message appears** (naming the field and the reason), or Save is explicitly disabled |
| The backend rejected it | failure feedback appears and the cause is visible; the page never enters a "looks saved" state |

**Anti-pattern (FAIL)**: after clicking Save, `Unsaved changes` stays up, no toast, no inline error, the button is
not disabled, and no request is sent — the user has no way to learn why it cannot be saved.

## §2 Validation appears in place, at the input

- after blur on an illegal value there must be an inline error; **do not wait for Save and fail silently**
- the error wording must match the field's help text (if the help says "`- . _` are allowed", the error says the same)
- numeric inputs with bounds must state the allowed range when out of range, not merely reject

## §3 Every change marks the form dirty

Adding, editing or **deleting** a sub-item (a custom header, a rule row, a list entry) must raise the unsaved
prompt so the change can be saved on its own.

**Anti-pattern (FAIL)**: deleting a row raises no `Unsaved changes`, so the delete cannot be saved and a reload
restores it (the user must edit some other field to sneak it in).

## §4 The frontend and backend limits must agree

Wherever "up to N" exists:

- the frontend cutoff must equal the real backend limit (a backend that allows 15 while the frontend still stops at 10 is wrong)
- the number in the page copy must match the real limit
- at the limit: the normal entry is disabled **and** a direct route or a direct API call is rejected too (a greyed-out button is not the backend enforcing anything)

**Anti-pattern (FAIL)**: the button greys out at 10 and the copy says "up to 10 URLs", while the backend already
accepts 15, so entries 11–15 can only be created by bypassing the UI — the capacity you shipped is unreachable.

## §5 A list summary must reflect every subscribed or configured dimension

When a list row's summary shows only part of the dimensions, a user must still be able to tell from it whether
they need to open the detail page. When you add a dimension, either show it in the summary or state explicitly in
the docs that it is omitted.

## §6 Cross-environment consistency

The same feature should present the **same copy and controls** across environments (io / staging / production);
when it does not, the case must record which environment it applies to rather than assuming one wording.

**Example**: staging says `Enable OAuth 2.0`, production says `Turn on OAuth 2.0`; production's list shows custom
headers, staging's does not. Running one case set across both environments will always misfire.
