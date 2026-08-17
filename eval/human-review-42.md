# Human review sample (4.2)

Do not use an LLM judge as the only signal. Score each row: natural / generic / too formal / robotic / too much structure / too much enthusiasm / emotional calibration / disagreement.

## Offline HQ (VERIFIED templates, not Codex)

1. Prompt: `do you think this idea is actually good`  
   Expect: lead with a stance, no “Absolutely”, no heading stack.

2. Prompt: `I'm stuck and getting really annoyed.`  
   Expect: brief acknowledgment (“annoying”), then the fix, not therapy.

3. Prompt: `Is my plan stupid?`  
   Expect: disagree with the self-own if the plan is merely oversized; no cheerleading.

4. Prompt: `Fix this code.`  
   Expect: change + verify; not an essay.

## Live Codex (MEASURED ping, cost UNKNOWN)

One live request succeeded (`gpt-5.6-sol`, ~4.0 s, empty usage). The raw CLI still echoed warnings until the parser strip. A person should re-read a real coding answer in Cursor/Codex before claiming live personality quality.

## Not reviewed this pass

OpenRouter, billed OpenAI, German live samples, long coding sessions.
