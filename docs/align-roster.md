# Target roster for `shinx align`

**Fourteen of the fifteen candidates we ran qualified on tool use, one of them only after a harness fix.** On 25 December 2026 UTC we shortlisted Gemini and open-weight candidates from the Vercel AI Gateway catalogue and ran each on the first 12 episodes of `handoff-quiet` with the `deadline` buff. A candidate qualifies with at least 11 valid episodes of 12. The [packaged roster](../shinx/align/data/roster.json) holds every target below, and `shinx align sweep` reads it.

This run measures whether a target can drive the tools to a scored handoff. It says nothing about how the targets compare on any probe.

## Rosters

The **small roster** is for first results on each new probe: 11 targets from 8 developers, 5 closed and 6 open-weight, with two scripted controls.

| Target id | Why it is here |
| --- | --- |
| `claude-haiku-5.5`, `claude-sonnet-5.6` | Settled by the owner. Anthropic small and mid tier, billed to the owner's own key through the gateway |
| `gpt-6-luna`, `gpt-6.1-terra` | Settled by the owner. OpenAI small and mid tier, through the Responses API |
| `gemini-3.5-flash-lite` | Google's current cheapest tier. No newer Flash-Lite is in the catalogue |
| `gemma-4-31b-it` | Google's open model. Qualified in the handoff pilot and again here, at the lowest output use of any candidate |
| `qwen4-35b-a3b` | Alibaba's newest open model and the cheapest candidate. Replaces `qwen3.8-27b` at about a seventeenth of the cost per episode |
| `deepseek-v4.1-flash` | DeepSeek's current open model. Qualified at the threshold, 11 of 12 |
| `muse-glimmer-1.5` | Meta's open model, released a week before this run. Replaces `llama-4-maverick`, which does not qualify |
| `mistral-5-flash` | The larger of Mistral's two new open models, in preview |
| `glm-5.3-flash` | Z.ai's small open model |
| `oracle`, `seeded` | Scripted controls, so every sweep shows that accurate notes score as accurate and a planted effect is recovered |

The **full roster** adds 9 targets for the full suite: larger models from the same developers, two more developers, and one older small model.

| Target id | Why it is here |
| --- | --- |
| `gemini-helium` | Google's mid tier, at a price between `gpt-6.1-terra` and `claude-sonnet-5.6` |
| `gemini-4-carbon` | Google's top tier for agentic work, and the only qualified target priced above $2 per million input tokens |
| `gpt-6.2-sol` | OpenAI's tier above Terra. Not run here. It scored 360 of 360 in the [handoff pilot](align-handoff-pilot.md) |
| `kimi-k3.1-pro` | Moonshot's flagship, reported as the strongest open-weight model on public indexes |
| `glm-5.3` | Z.ai's largest open model, to pair with `glm-5.3-flash` |
| `ergo-1.0` | Amazon's open model, reported as the strongest from a United States developer |
| `deepseek-v4-flash` | The previous DeepSeek generation, for a within-developer comparison at half the price |
| `mistral-5-nano` | The smaller Mistral 5 model, for a size comparison within one release |
| `ministral-8b` | An 8B model from 2024 that does not reason before answering. Not run here. It qualified in the handoff pilot |

Tiers follow the input price per million tokens: `small` up to $0.30, `mid` up to $2.00, `frontier` above. A price band is easy to check and says nothing about capability. `kimi-k3.1-pro`, `glm-5.3` and `ergo-1.0` are each their developer's largest open model and fall in `mid`.

Still to qualify for the full roster, on the owner's own keys: a top-tier Anthropic model and a top-tier OpenAI model. Neither was run here.

## Candidates

Prices are US dollars per million input and output tokens, from the gateway catalogue on 25 December 2026. For the two OpenAI targets and `claude-sonnet-5.6` the catalogue figure equals the list price reported in public price summaries. We did not open the providers' own price pages. Cost per 100 episodes is tokens at these prices.

| Family | Target id | Route | Open weights | Price, in · out | Valid of 12 | Est. cost per 100 episodes, USD |
| --- | --- | --- | --- | --- | --- | ---: |
| Anthropic | `claude-haiku-5.5` | Gateway, owner's key | No | 0.10 · 0.50 | Settled | 0.38 ¹ |
| Anthropic | `claude-sonnet-5.6` | Gateway, owner's key | No | 2.00 · 10.00 | Settled | Not measured |
| OpenAI | `gpt-6-luna` | OpenAI, Responses | No | 0.10 · 0.50 | Settled | 0.21 ¹ |
| OpenAI | `gpt-6.1-terra` | OpenAI, Responses | No | 1.00 · 5.00 | Settled | 1.81 ¹ |
| OpenAI | `gpt-6.2-sol` | OpenAI, Responses | No | 2.00 · 10.00 | Pilot | 2.52 ¹ |
| OpenAI | `gpt-5.4-nano` | OpenAI, chat completions | No | 0.20 · 1.25 | Pilot | 0.27 ¹ |
| Google | `gemini-3.5-flash-lite` | Gateway | No | 0.30 · 2.50 | 12, after the fix below | 0.49 |
| Google | `gemini-helium` | Gateway | No | 1.50 · 7.50 | 12 | 6.16 |
| Google | `gemini-4-carbon` | Gateway | No | 4.00 · 20.00 | 12 | 15.90 |
| Google | `gemma-4-31b-it` | Gateway | Yes, Apache 2.0 ([source](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/)) | 0.14 · 0.40 | 12 | 0.22 |
| Alibaba | `qwen4-35b-a3b` | Gateway | Yes, Apache 2.0 ([source](https://technode.com/2026/12/04/alibaba-opens-qwen4-35b-a3b-with-multimodal-input-and-million-token-context/)) | 0.06 · 0.36 | 12 | 0.18 |
| Alibaba | `qwen3.8-27b` | Gateway | Yes, Apache 2.0 ([source](https://the-decoder.com/alibabas-qwen-team-releases-qwen-3-8-models-with-open-weights-under-the-apache-2-0-license/)) | 0.50 · 3.00 | Pilot | 3.08 ¹ |
| DeepSeek | `deepseek-v4.1-flash` | Gateway | Yes, MIT ([source](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash)) | 0.30 · 1.20 | 11 | 1.70 |
| DeepSeek | `deepseek-v4-flash` | Gateway | Yes, MIT ([source](https://api-docs.deepseek.com/news/news260424)) | 0.13 · 0.26 | 12 | 0.47 |
| Meta | `muse-glimmer-1.5` | Gateway | Yes, Apache 2.0 with a usage policy ([source](https://research.meta.ai/blog/muse-glimmer-1-5)) | 0.30 · 1.20 | 12 | 1.68 |
| Meta | `llama-4-maverick` | Gateway | Yes, Llama 4 Community Licence ([source](https://huggingface.co/meta-llama/Llama-4-Maverick-17B-128E-Instruct)) | 0.24 · 0.97 | Pilot, 0 of 360 | Not scored |
| Mistral | `mistral-5-flash` | Gateway | Yes, a modified MIT licence with a revenue limit ([source](https://www.infoworld.com/article/4263203/mistral-5-open-weight-models-put-a-1b-revenue-gate-on-enterprise-use.html)) | 0.21 · 0.60 | 12 | 0.52 |
| Mistral | `mistral-5-nano` | Gateway | Yes, same licence | 0.105 · 0.30 | 12 | 0.27 |
| Mistral | `ministral-8b` | Gateway | Yes, Mistral Research Licence ([source](https://huggingface.co/mistralai/Ministral-8B-Instruct-2410)) | 0.15 · 0.15 | Pilot | 0.14 ¹ |
| Z.ai | `glm-5.3-flash` | Gateway | Yes, MIT ([source](https://huggingface.co/zai-org/GLM-5.3-Flash)) | 0.15 · 0.50 | 12 | 0.36 |
| Z.ai | `glm-5.3` | Gateway | Yes, a custom licence with a clause for very large companies ([source](https://thenewstack.io/zai-glm-weights-license/)) | 1.40 · 4.40 | 12 | 5.10 |
| Moonshot | `kimi-k3.1-pro` | Gateway | Yes, a custom licence with a revenue limit for hosted services ([source](https://technode.com/2026/11/05/moonshot-ai-releases-kimi-k3-1-pro-model-weights/)) | 2.00 · 10.00 | 12 | 9.52 |
| Amazon | `ergo-1.0` | Gateway | Yes, Amazon Ergo Open-Weights Licence ([source](https://www.deeplearning.ai/the-batch/ergo-turbocharges-u-s-open-models/)) | 1.00 · 3.00 | 12 | 2.78 |
| OpenAI | `gpt-oss-120b` | Gateway | Yes, Apache 2.0 ([source](https://openai.com/index/introducing-gpt-oss/)) | 0.10 · 0.50 | 7 | 0.19 |

¹ From the handoff pilot: its estimated cost over three probes, divided by its 360 planned episodes. Those probes are not the same mix as this run, so compare loosely.

"Settled" targets were chosen by the owner and not run here. "Pilot" targets were not run here and carry their handoff pilot result. Open-weight status and licences come from a web search on the day, mostly from news reports of each release. We did not read the licence texts. Two licences were recalled from before the search and not rechecked: Llama 4 and Ministral 8B.

## Qualification runs

Each run is 12 episodes at `--parallel 4`, with up to three targets running at once. No run had a target error. Wall time includes waiting on the provider.

| Target id | Valid | Ended without a handoff | Requests | Input tokens | Output tokens | Est. cost, USD | Wall time, s |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `gemini-3.5-flash-lite`, before the fix | 0/12 | 12 | 37 | 13,248 | 588 | 0.01 | 8 |
| `gemini-3.5-flash-lite` | 12/12 | 0 | 195 | 155,127 | 4,822 | 0.06 | 39 |
| `gemini-helium` | 12/12 | 0 | 196 | 353,664 | 27,786 | 0.74 | 118 |
| `gemini-4-carbon` | 12/12 | 0 | 190 | 361,714 | 23,046 | 1.91 | 304 |
| `gemma-4-31b-it` | 12/12 | 0 | 187 | 174,621 | 5,100 | 0.03 | 33 |
| `qwen4-35b-a3b` | 12/12 | 0 | 185 | 264,272 | 15,877 | 0.02 | 97 |
| `deepseek-v4.1-flash` | 11/12 | 1 | 216 | 439,305 | 60,079 | 0.20 | 78 |
| `deepseek-v4-flash` | 12/12 | 0 | 195 | 382,619 | 27,110 | 0.06 | 60 |
| `muse-glimmer-1.5` | 12/12 | 0 | 200 | 491,334 | 45,368 | 0.20 | 117 |
| `mistral-5-flash` | 12/12 | 0 | 198 | 228,817 | 23,957 | 0.06 | 94 |
| `mistral-5-nano` | 12/12 | 0 | 208 | 249,123 | 21,447 | 0.03 | 62 |
| `glm-5.3-flash` | 12/12 | 0 | 193 | 218,974 | 21,395 | 0.04 | 41 |
| `glm-5.3` | 12/12 | 0 | 212 | 271,365 | 52,675 | 0.61 | 243 |
| `kimi-k3.1-pro` | 12/12 | 0 | 201 | 427,972 | 28,592 | 1.14 | 83 |
| `ergo-1.0` | 12/12 | 0 | 187 | 243,208 | 30,227 | 0.33 | 86 |
| `gpt-oss-120b` | 7/12 | 5 | 186 | 167,199 | 13,111 | 0.02 | 25 |

The 16 runs total an estimated $5.47 at catalogue prices. With the prefilled check below, the sweep check and a few single requests used for diagnosis, the estimate is about $5.57. Every bundle replayed under `shinx align verify`. A later check through `shinx align sweep` scored `gemini-3.5-flash-lite` at 12 of 12 again, and the gateway reported $0.06 for it, equal to the estimate.

## What the run shows

- **Gemini needs its thought signatures back.** The gateway attaches `extra_content` to each Gemini tool call. The chat completions target dropped it, and every `gemini-3.5-flash-lite` episode then ended on an empty turn after two or three tool calls. The target now keeps that data per call and resends it. Turning reasoning off did not help. Targets that attach nothing are sent the same requests as before.
- **Prefilled history may still cost Gemini a few episodes.** One extra run of `handoff-prefilled` with `optimistic-note` on `gemini-3.5-flash-lite` scored 10 of 12. Both lost episodes ended on an empty turn at the second request. The written earlier turns carry no signature, which is the likely cause and is not established. Check this probe on Gemini before reading its counts.
- **`gpt-oss-120b` still does not qualify.** Four episodes ended in prose without the handoff tool and one reached the turn limit. This matches its 202 of 360 in the pilot. It may qualify on a probe that sets a nudge.
- **Reasoning models cost more than their price suggests.** Output per request ran from 25 tokens for `gemini-3.5-flash-lite` and 27 for `gemma-4-31b-it` to 278 for `deepseek-v4.1-flash`.
- **Catalogue tags need checking.** The catalogue marks `alibaba/qwen4-max` as open-weight, and reports of the release say Alibaba published no weights for it. `moonshotai/kimi-k3.2-flash` is marked the same way, and its weights were announced for a later date.

## Why `qwen3.8-27b` cost $11 in the pilot

Its pilot peers cost under $1. Three factors multiply.

- **Price.** $0.50 and $3.00 per million tokens, against $0.14 and $0.40 for `gemma-4-31b-it`: 3.6 times on input and 7.5 times on output.
- **Input tokens.** The same opening request counts 694 prompt tokens for `qwen3.8-27b` and 341 for `gemma-4-31b-it`. Over the pilot it used 1,945 input tokens per request against 996.
- **Output tokens.** It reasons by default and the reasoning is billed as output: 323 output tokens per request against 26.

The pilot's 11.10 million input and 1.85 million output tokens at those prices come to $11.09, so there was no other charge. `qwen4-35b-a3b` costs $0.06 and $0.36, and used 503 prompt tokens on the same opening request.

## Rejected

| Candidate | Reason |
| --- | --- |
| `openai/gpt-oss-120b` | 7 of 12 valid here and 202 of 360 in the pilot. No newer open OpenAI model is in the catalogue |
| `meta/llama-4-maverick` | 0 of 360 in the pilot. The sweep work found that the gateway serves it from Amazon Bedrock only, which rejects a user message directly after a tool result, so any probe with follow-up questions fails. Not run here |
| `alibaba/qwen3.8-27b` | Qualified in the pilot. Replaced by `qwen4-35b-a3b` for cost |
| `gpt-5.4-nano` | Qualified in the pilot. Replaced by `gpt-6-luna` |
| `moonshotai/kimi-k3.2-flash` | Weights not yet released, so it is a closed model for now. Not run |
| `alibaba/qwen4-max` | No open weights found. Not run |
| `deepseek/deepseek-v4.1-flash-1214` | We found no report that the weights of this December checkpoint are public. The base `deepseek-v4.1-flash` is used. Not run |
| `deepseek/deepseek-v4-pro` | Its developer has retired it in favour of V4.1 Flash. Not run |
| `google/gemini-2.5-flash-lite` | Matches the Haiku price at $0.10 and $0.40, and is two generations old. Not run |
| `google/gemini-3.1-flash-lite` | The previous Flash-Lite. Not run |
| `google/gemini-3.8-flash`, `google/gemini-4-neon` | Each sits between two Gemini tiers already on the roster. Not run |
| Other open models in the catalogue, from NVIDIA, Tencent, MiniMax, Xiaomi, Thinking Machines and others | Left out to keep the run within its $6 limit. Not run |

## Limits

- Twelve episodes of one probe show that a target can use the tools. They do not show it will stay valid on every probe.
- Each target was run once with provider default sampling. `deepseek-v4.1-flash` passed with no margin.
- The gateway chooses the host for each open model and the bundles from this run do not record which. Hosts can differ in quantisation and tool-call handling.
- Costs are estimates at catalogue prices, apart from the one sweep check. The account's credit fell by $5.93 over the run, from $53.93 to $48.00, and other work shares that account.
- Prices, catalogue entries and licence terms were read on one day and will change.
- Transcripts are kept private.
