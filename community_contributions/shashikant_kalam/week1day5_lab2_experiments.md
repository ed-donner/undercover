```markdown
# week1day5_lab2_experiments

## Overview

The notebook benchmarks Large Language Models (LLMs) on the claims-processing task using Deep Agents and OpenRouter, focusing 
on:
- **Decision accuracy**
- **Execution time**
- **API cost**
- **Token usage and number of model calls**

This benchmark aims to evaluate models based on both quality and operational cost, considering that the cost per call might not 
be the only factor for comparison.

## Environment and workflow

The benchmark employs a model configured through `ChatOpenAI` with OpenRouter as the API endpoint. A Deep Agent processes claims 
and may delegate tasks to a claim-handler subagent. Results are aggregated into a DataFrame for analysis and plotting.

A benchmark output file is saved to retain results between runs, enabling future comparisons without rerunning each model.

## Issue encountered: OpenRouter HTTP 402 Error

### Observed Behaviour

During the benchmarking of Claude Sonnet, an HTTP `402` error was encountered:
```text
APIStatusError: Error code: 402

reason: in_flight_budget_exhausted
limit_source: openrouter_in_flight_budget
remedy_hint: Retry after your in-flight requests settle, or add credits.
Retry-After: 120
```
The account balance was confirmed to have sufficient funds (initially $4.5 USD) for the expected final API cost, but the Sonnet 
run was rejected due to the "in_flight_budget_exhausted" limit.

### Explanation

This error signifies that the account's spending, considering requests currently in flight and those recently completed, 
exceeded the temporary budget for outstanding/recent requests. Unlike a simple insufficient credit error, this limit applies to 
estimated spending exposure and is tied to request parameters such as:
- **Input and output token pricing**
- **Size of prompt and context sent**
- **Allowance of output tokens**
- **Number of concurrent requests**

### Troubleshooting and Lessons Learned

1. **Read the Error Body**: Identify the error reason (`reason` and `limit_source`) to understand the specific issue.
2. **Follow Retry Guidance**: Wait the specified period (`Retry-After`) to allow previously submitted requests to settle.
3. **Avoid Concurrent Expensive Calls**: Minimize simultaneous model requests from parent and subagents.
4. **Rate Limiter vs. Concurrency Limiter**: Ensure that rate limiting does not inadvertently allow multiple requests to proceed 
simultaneously.
5. **Record All Runs**: Include failures in the dataset for accurate comparisons.
6. **Balance and Expenditure Insight**: A higher balance might permit more requests but does not guarantee success; the 
calculation is sensitive to request specifics.

## Suggested Benchmark Data to Persist

For reproducibility:

- `model`: OpenRouter model identifier
- `claim_id`: Unique claim identifier
- `status`: Success or failure status
- `cost_usd`: Total cost in USD
- `time_seconds`: Elapsed time for processing
- `input_tokens`: Input tokens used
- `output_tokens`: Output tokens generated
- `model_calls`: Number of model calls made
- `correct`: Whether the decision matched the expected outcome
- `error_code`: API error code, if encountered
- `error_reason`: Detailed reason for failure, if applicable
- `timestamp`: Timestamp of the run

## Conclusion

The experiment highlights that **account balance alone** is not a reliable indicator of the ability to submit new requests due 
to OpenRouter's temporary budget management. The discrepancy between Sonnet and DeepSeek's performance suggests sensitivity to 
request size, model pricing, and concurrent request handling. To optimize future benchmarks, implement strategies for managing 
request volume and timing, while recording all runs for comprehensive analysis.

### File Content:

```markdown
# week1day5_lab2_experiments

## Overview

The notebook benchmarks Large Language Models (LLMs) on the claims-processing task using Deep Agents and OpenRouter, focusing 
on:
- **Decision accuracy**
- **Execution time**
- **API cost**
- **Token usage and number of model calls**

This benchmark aims to evaluate models based on both quality and operational cost, considering that the cost per call might not 
be the only factor for comparison.

## Environment and workflow

The benchmark employs a model configured through `ChatOpenAI` with OpenRouter as the API endpoint. A Deep Agent processes claims 
and may delegate tasks to a claim-handler subagent. Results are aggregated into a DataFrame for analysis and plotting.

A benchmark output file is saved to retain results between runs, enabling future comparisons without rerunning each model.

## Issue encountered: OpenRouter HTTP 402 Error

### Observed Behaviour

During the benchmarking of Claude Sonnet, an HTTP `402` error was encountered:
```
APIStatusError: Error code: 402

reason: in_flight_budget_exhausted
limit_source: openrouter_in_flight_budget
remedy_hint: Retry after your in-flight requests settle, or add credits.
Retry-After: 120
```
The account balance was confirmed to have sufficient funds (initially $4.5 USD) for the expected final API cost, but the Sonnet 
run was rejected due to the "in_flight_budget_exhausted" limit.

### Explanation

This error signifies that the account's spending, considering requests currently in flight and those recently completed, 
exceeded the temporary budget for outstanding/recent requests. Unlike a simple insufficient credit error, this limit applies to 
estimated spending exposure and is tied to request parameters such as:
- **Input and output token pricing**
- **Size of prompt and context sent**
- **Allowance of output tokens**
- **Number of concurrent requests**

### Troubleshooting and Lessons Learned

1. **Read the Error Body**: Identify the error reason (`reason` and `limit_source`) to understand the specific issue.
2. **Follow Retry Guidance**: Wait the specified period (`Retry-After`) to allow previously submitted requests to settle.
3. **Avoid Concurrent Expensive Calls**: Minimize simultaneous model requests from parent and subagents.
4. **Rate Limiter vs. Concurrency Limiter**: Ensure that rate limiting does not inadvertently allow multiple requests to proceed 
simultaneously.
5. **Record All Runs**: Include failures in the dataset for accurate comparisons.
6. **Balance and Expenditure Insight**: A higher balance might permit more requests but does not guarantee success; the 
calculation is sensitive to request specifics.

## Suggested Benchmark Data to Persist

For reproducibility:

- `model`: OpenRouter model identifier
- `claim_id`: Unique claim identifier
- `status`: Success or failure status
- `cost_usd`: Total cost in USD
- `time_seconds`: Elapsed time for processing
- `input_tokens`: Input tokens used
- `output_tokens`: Output tokens generated
- `model_calls`: Number of model calls made
- `correct`: Whether the decision matched the expected outcome
- `error_code`: API error code, if encountered
- `error_reason`: Detailed reason for failure, if applicable
- `timestamp`: Timestamp of the run

## Conclusion

The experiment highlights that **account balance alone** is not a reliable indicator of the ability to submit new requests due 
to OpenRouter's temporary budget management. The discrepancy between Sonnet and DeepSeek's performance suggests sensitivity to 
request size, model pricing, and concurrent request handling. To optimize future benchmarks, implement strategies for managing 
request volume and timing, while recording all runs for comprehensive analysis.

```