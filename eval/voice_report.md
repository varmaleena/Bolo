# Bolo voice end-to-end report

Generated 2026-11-30 20:21 by `eval/voice_e2e.py` against the live gateway (Gemini Live native audio on Vertex AI).
Worker speech is Gemini-synthesized audio streamed in real time; noise is synthetic dock noise (rumble, hiss, 100 Hz hum) mixed at the stated SNR.

- Scenarios passed: 1/3
- Voice latency (end of speech → first reply audio, gateway-measured): p50 3372 ms, p95 9283 ms, n=6
- Barge-in turns where Bolo stopped speaking: 5

## hero (Hinglish, SNR 10.0 dB) — FAIL
Task None → None

| Worker said | Heard | Tools | Bolo replied | Latency | Interrupted |
|---|---|---|---|---:|---|
| Sharma Traders ka maal aaya hai, pachees carton, teen damaged hain. |  | — |  | — |  |
| Ruko, pachees nahi, atthaees carton. | रुको 25 नहीं 28 कार्टन। | apply_correction | Connection restored. Kya bolte the?Koi task nahi hai abhi. Pehle delivery bataiye. | 7915 | yes |
| Haan, theek hai, confirm. | हां ठीक है। | confirm, confirm | Connection restored. Haan, kya confirm karna hai? | 9283 | yes |

## clarify (Hinglish, SNR 10.0 dB) — FAIL
Task task-fd2a66c1 → cancelled

| Worker said | Heard | Tools | Bolo replied | Latency | Interrupted |
|---|---|---|---|---:|---|
| Sharma ka maal aaya hai, das carton, ek damaged. | Sharma ka maal aaya hai 10 cartoon, ek damaged. | submit_task | Sharma Traders | 3794 |  |
| Sharma Textiles. | Sharma Textile is | submit_task | ya Sharma Textiles?Sharma Textiles: 10 carton aaye, 1 damaged, claim ₹2,800. | 2788 | yes |
| Nahi, cancel kar do. | नहीं, कैंसिल कर दो। | confirm | Confirm? | — | yes |

## tanglish (Tanglish, SNR 10.0 dB) — PASS
Task task-898063f7 → cancelled

| Worker said | Heard | Tools | Bolo replied | Latency | Interrupted |
|---|---|---|---|---:|---|
| Patel Packaging la irundhu irubathu box vandhuchu, rendu damage aagiduchu. | પટેલ પકેજિંગ 20 બોક્સ, 2 ડેમેજ. | submit_task | Patel Packaging: 20 carton aaye, 2 | 2950 |  |
| Cancel pannunga. | Cancel. | confirm | damaged, claim ₹3,000. Confirm?Task cancelled; nothing was saved. | 2224 | yes |
