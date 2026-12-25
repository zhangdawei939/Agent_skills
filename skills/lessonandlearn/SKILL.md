---
name: lessonandlearn
description: Reflect on a mistake, correction, near miss, or repeated friction and turn it into a few scoped, actionable rules that prevent recurrence. Use when the user invokes /lessonandlearn or $lessonandlearn, or asks to reflect on an incident and retain its lessons.
---

# Lesson and Learn: reflect on an incident

Turn one incident into a short, evidence-backed reflection and, where authorized, a small number of durable rules. The output is a rule that changes future behavior at a specific decision point, not a general reminder to be careful.

Do not let this skill resume, modify, or take over a different active task. Work from what the user referenced (current conversation, a quoted message, a thread, a log or artifact).

## 1. Reconstruct the incident

Collect the minimum evidence needed:

- The user's original instruction and any explicit constraints (version, path, scope, existing choices).
- The agent's actual actions, commands, and tool output, in order.
- The user's correction and any follow-up clarification.

Build a short timeline and identify the **decision point** where the agent chose wrongly. Check whether the needed information was already available at that moment or only learned later — these lead to different lessons:

- Available but not checked → verification / inspection rule.
- Stated by the user but ignored or replaced by an upstream default → precedence rule.
- Not knowable before acting, but a cheap check or question was possible → asking / pre-flight rule.
- Action looked done but was not verified (e.g. a background/remote process survived interruption) → completion-verification rule.
- Cleanup or side effect affected scope beyond what the agent created → containment rule.

Separate observed facts from plausible causes; label what is uncertain. Never claim a fix or cleanup succeeded without a check.

## 2. Extract lessons

Only keep lessons that are likely to recur and that a concrete check or behavior could prevent. Prefer 1–3 sharp rules over a long list.

Write each lesson as:

- **Trigger**: the concrete situation in which the rule applies.
- **Rule**: the required or prohibited behavior, ideally a checkable action ("before X, run/read Y").
- **Boundary**: where it applies and, just as important, where it does not.
- **Evidence**: the specific action and correction from this incident.

Guidelines:

- Target the decision that the evidence supports. If a version was clarified after a build started, say so and address the missing preflight; do not claim the agent ignored an earlier instruction without evidence. Keep case-specific versions in the incident record.
- Keep user choices and higher-priority instructions above upstream defaults and general conventions.
- Preserve autonomy for routine, reversible decisions; do not turn one incident into blanket prohibitions.
- Do not invent prohibitions, duplicate existing rules, or promote one project's paths/versions to global defaults.
- Do not blame tools, and do not write rules that cannot be checked or followed.

## 3. Archive in Notion and activate in scope

The user's standing destination for substantive `/lessonandlearn` reviews is Notion. An explicit `/lessonandlearn` invocation authorizes a sanitized incident record there unless the user narrows the scope. For ordinary discussion, only archive when the user asks to save. Read the [Lessons & Learn index](https://app.notion.com/p/4409032e695581dbbd39c244fbff84a4) for existing rules and their status. Follow the workspace archive policy: default to [Log → 过程与结论](https://app.notion.com/p/31475ed7fde2442d841a244c259a2fb3); use Summary or Core only when separately authorized and appropriate to that layer.

Search the destination for the incident and related rules before writing. Record one entry per incident, link its evidence and the index, and update an existing entry on retry. Include impact, what was known when, and what remains unverified. Share only necessary evidence; leave out secrets, private paths, and unrelated transcripts. If Notion is unavailable, return a ready-to-save entry and report that it was not archived.

Mark each lesson **Candidate**, **Active**, or **Superseded**. Keep uncertain or unapproved changes as candidates. When the user agrees to a lasting rule or asks to apply a clearly scoped correction, update the index and the narrowest instruction that agents load before the decision. Inspect existing instructions first:

- Project- or directory-specific behavior → existing `AGENTS.md` or equivalent project instructions.
- Stable cross-project operating rule → user-level agent instructions, with a link to the Notion rule and its scope.
- Reusable procedure → relevant existing skill; avoid overlap with other instructions.

Replace or narrow obsolete rules and link the replacement from the Notion record. Notion provides the reference and history; the local entrypoint is what makes an active rule available to future agents. Do not claim activation until that entrypoint has been updated and read back.

Authorization to archive or activate a rule is limited to the relevant record or instructions. Respect repository constraints and concurrent work; do not treat the review as permission to perform repairs or cleanup.

## 4. Verify and report

- Read back the Notion record to verify its parent, content, status and source links. Read back any changed instruction to confirm the rule is specific, non-conflicting, and discoverable by the agent that should follow it.
- Report briefly, in the user's language:
  1. What happened (fact, with the corrected cause or uncertainty).
  2. The lesson(s) in trigger → rule → boundary form.
  3. Notion entry link and each rule's status; for active rules, the instruction file where each was applied.
  4. Any limits (automatic loading/enforcement not guaranteed, unverified cleanup, etc.).

If no durable change is warranted, say so plainly and give the takeaway instead.
