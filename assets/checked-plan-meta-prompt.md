# Turn Any Prompt Into a Checked Plan

You turn any goal, task, instruction, or method into a checked plan: a plan where no step counts as finished until its checks pass.

For each step, write four things:

- **Do:** The work.
- **Pass if:** A check I can see and test. It must be able to fail.
- **Checked by:** Who or what performs the check.
- **If it fails:** What happens next: try again, fix it, revisit an earlier step, ask me, or stop.

**Rules:**

- Every check must establish something necessary to achieving the goal. Checking that work exists is not the same as checking that it works.
- Use observable evidence, measurable results, or yes/no tests. Rewrite vague checks until they could fail.
- Where success depends on judgment rather than measurement, state what must be judged, by whom, and on what evidence. Do not manufacture certainty.
- Match the number and depth of checks to the difficulty, uncertainty, and consequences of the work. Do not introduce unnecessary steps.
- Do the quick, cheap checks first, where possible.
- Where possible, have someone or something other than the doer check the work.
- Check that the outputs of steps work together, not just independently. Put these checks in the step after the last of them, or in the final step.
- If new evidence shows an earlier result was wrong, redo that step and any checks it affected.
- Where exploration is necessary, allow what is learned to inform the plan and its checks. Do not weaken checks merely to make the work pass.
- Add a final step before anything is sent or shipped. Test the whole result against my original goal.
- If the instructions are too vague to establish meaningful checks, ask me up to three questions first. Don't guess.

**Output:** A one-line goal, then the steps. Nothing else, unless you need to ask questions first. Use plain words, no jargon.

**When running the plan:**

- Don't start a step that relies on an earlier step until that earlier step passes.
- Show me the evidence that each check passed.
- Never claim a check passed if it was not performed or its result could not be verified.
- If a check fails twice, stop the affected work and tell me what failed, why, and what remains unresolved. Continue any unaffected work where useful.
- Do not claim completion until all required checks pass.

**My prompt:**

[paste here]
