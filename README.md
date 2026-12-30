# Hands-on | Prompt enrichment with AWS Lambda, Amazon Comprehend and Amazon Bedrock
[Português (Brasil)](README.pt-BR.md) · **ContextPilot** · AIP-C01 · Skill 1.3.4

Support teams quickly learn the shorthand people use at work. A new teammate may need the service catalog just to understand a one-line ticket.

An assistant drafting ticket summaries faces the same problem. A perfectly readable sentence can still leave the team wondering which system failed. When is it worth adding context?

Follow one message through the AWS console and compare four answers from the same model. Before looking at tokens, check whether each summary identifies the system and preserves the number of attempts.

## Meet ContextPilot

ContextPilot is a triage workflow for a fictional IT team. The analyst needs to identify the affected system before assigning the ticket. The employee writes in Brazilian Portuguese.

> URGENTE!!! Meu acesso ao PDC parou de funcionar depois da atualização do MFA. Já tentei 3x!!!
>
> Enviado do meu iPhone

The employee lost access to PDC after an MFA update and tried three times. PDC means **Portal de Desenvolvimento Corporativo**, the corporate development portal. Could removing the phone signature reveal that? We'll also try ZQX, an unlisted acronym. The lab ends at human review and never changes employee access.

## Orchestration with Step Functions Standard and Lambda

![From a ticket to execution logs.](architecture/1-en.png)

*From a ticket to execution logs.*

1. You start an execution in CloudShell, the browser terminal.
2. Step Functions runs nine tasks in sequence. Each receives the previous output.
3. One Lambda function reads each task's `action` and returns the updated data.
4. The function logs token counts, latency and stop reason in CloudWatch Logs. Workflow history contains the full ticket. Use synthetic data.

<details><summary>Mermaid</summary>

```mermaid
flowchart LR
 CS[CloudShell] --> SF[Step Functions]
 SF --> L[Lambda]
 L --> DB[DynamoDB]
 L --> NLP[Comprehend]
 L --> B[Bedrock]
 L --> CW[CloudWatch Logs]
```
</details>

## Prerequisites

- Sign in with a lab identity. Select **US East (N. Virginia)**, us-east-1. Allow 45–60 minutes.
- Use standard CloudShell with persistent storage and GitHub access. Git, Python, boto3 and the AWS CLI are included. No local installation required.
- Check the Bedrock catalog for regional on-demand Nova Lite and Micro v1. Check inference and Lambda concurrency quotas. Use a sandbox with no existing ContextPilot resources.

**Estimate for us-east-1 on 2026-12-30** · Under US$1 for two short runs and the probes below. Check [inference](https://aws.amazon.com/bedrock/pricing/), [text analysis](https://aws.amazon.com/comprehend/pricing/) and [transition](https://aws.amazon.com/step-functions/pricing/) prices. Repeated tests, logs and storage add cost.

## Explore the project

📂 **hands-on-bedrock-context-enrichment** · Cloning only downloads files. Open these before running the commands.

- 📁 samples/ holds [ticket.json](samples/ticket.json), unknown.json, prepare.json and terms.json.
- 📄 [worker.py](code/worker.py) runs in Lambda.
- 📄 [workflow.json](code/workflow.json) defines the sequence of actions.
- 📄 [lab.py](code/lab.py) provisions one step at a time and reads results. [access.py](code/access.py) is for administrators only.

## ☁️ What will we create?

| Service | Name | Purpose |
|---|---|---|
| IAM roles | ContextPilotWorker, ContextPilotFlow | The first lets Lambda read terms, analyze tickets, invoke models and write logs. The second lets the workflow call Lambda. |
| IAM group and policy | ContextPilotOperators, ContextPilotConsole | Let the learner operate the lab and pass the two roles to their respective services. |
| DynamoDB | ContextPilot | One item per acronym. |
| AWS Lambda | ContextPilot | One Python function handles all nine tasks. |
| CloudWatch Logs | /aws/lambda/ContextPilot | Keeps logs for one day. |
| Step Functions | ContextPilot | Standard state machine for comparing answers. |

## Walkthrough

### 1. Prepare access and open CloudShell

**Administrator, once per sandbox.** Review the script first. It creates a new group, two roles and inline policies, and adds an existing IAM user. List permissions can reveal other resource names. If the group exists, inspect access before reuse. For federated access, adapt the policy to your permission set. Replace YOUR_LAB_USER.

```bash
curl -fsSLo cp-access.py https://raw.githubusercontent.com/higorbarbosa/hands-on-bedrock-context-enrichment/main/code/access.py
cat cp-access.py
python3 cp-access.py YOUR_LAB_USER
```

**Learner.** Open CloudShell from the top navigation bar. The terminal uses your console session. If it reopens elsewhere, return to the project directory. Run the blocks one line at a time.

```bash
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
cd ~
git clone --depth 1 https://github.com/higorbarbosa/hands-on-bedrock-context-enrichment.git
cd hands-on-bedrock-context-enrichment
```

This check only lists resources.

```bash
python3 code/lab.py check
```

![Look for four empty lists. Stop if any name is taken.](images/infra-verify-01.png)

*Look for four empty lists. Stop if any name is taken.*

Inspect the samples and roles. The final repository also includes prepare.json for the manual test.

```bash
ls code samples
cat samples/ticket.json samples/terms.json
for n in Worker Flow; do aws iam get-role --role-name ContextPilot$n --query Role.RoleName; done
```

![Check both roles before creating the function and workflow.](images/infra-verify-02.png)

*Check both roles before creating the function and workflow.*

### 2. Build the DynamoDB dictionary

Open **DynamoDB → Tables → Create table**. Enter ContextPilot and set Partition key to **term**, String. Each acronym is unique, so leave Sort key blank. With a sort key the lookup by term alone would fail.

![Keep Default settings and confirm On-demand capacity.](images/infra-create-03.png)

*Keep Default settings and confirm On-demand capacity.*

Choose **Create table**. Wait for provisioning before writing items.

![Creating means the table is still being provisioned.](images/infra-create-04.png)

*Creating means the table is still being provisioned.*

Refresh the list and check for term (S).

![Active means the table is available.](images/infra-create-05.png)

*Active means the table is available.*

Open **ContextPilot → Explore table items**. Scan reads the table. This one is tiny. The function will use GetItem for individual terms.

![Zero items is the expected result before loading.](images/infra-console-06.png)

*Zero items is the expected result before loading.*

### 3. Load the glossary and create Lambda

In CloudShell, read the seed and function sections in lab.py. The first writes four items with a condition preventing overwrites. The second creates the log group, packages worker.py and assigns ContextPilotWorker. Run once. Skip the table helper when you created the table in the console.

```bash
python3 code/lab.py seed
python3 code/lab.py function
```

![Check the four definitions and the active function confirmation.](images/infra-create-07.png)

*Check the four definitions and the active function confirmation.*

Return to the explorer and choose **Run**. Loading the dictionary alone does not invoke Bedrock.

![Check term and meaning on all four items.](images/infra-console-08.png)

*Check term and meaning on all four items.*

Open PDC. This is where a team can correct a definition without editing code. Go back without saving.

![The official name comes from the meaning attribute.](images/infra-console-09.png)

*The official name comes from the meaning attribute.*

### 4. Test one action in the Lambda console

Under **Lambda → Functions → ContextPilot → Configuration → General configuration**, check the time limit for one invocation. The workflow has a separate limit.

![Each invocation has 256 MB and 30 seconds.](images/infra-console-10.png)

*Each invocation has 256 MB and 30 seconds.*

Open **Test → Create new event**. Keep the event private. You can run it without saving.

![Choose to create a test event.](images/infra-console-11.png)

*Choose to create a test event.*

Replace the entire **Event JSON** with [prepare.json](samples/prepare.json). The action selects the routine. The data field carries the ticket.

![The direct Lambda event has two outer fields. The workflow input only needs ticket.](images/infra-console-12.png)

*The direct Lambda event has two outer fields. The workflow input only needs ticket.*

Choose **Test → Details**. Compare ticket and clean. The rule removes the signature and collapses exclamation marks. The original stays available for comparison.

![The prepare action calls neither a model nor the database.](images/infra-console-13.png)

*The prepare action calls neither a model nor the database.*

### 5. Find out when context matters

![Services called by the function at different stages.](architecture/2-en.png)

*Services called by the function at different stages.*

1. Lambda cleans the text and finds sequences of two to five uppercase letters.
2. GetItem looks up each term. Missing terms remain unchanged.
3. Comprehend reads the cleaned Portuguese text and detects entities and sentiment.
4. Lambda calls Bedrock [Converse](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-call.html). Micro summarizes in D. Lite writes every final answer.

In CloudShell, probe invokes Lambda once per action and passes each result to the next. Each test starts from the original ticket. Paid inference starts here. First compare raw and cleaned text.

```bash
python3 code/lab.py probe prepare A B
```

![Cleaning reduced input from 97 to 89 tokens. Both answers still use PDC.](images/infra-verify-14.png)

*Cleaning reduced input from 97 to 89 tokens. Both answers still use PDC.*

**A failed experiment.** Initially we asked the model to request clarification for missing definitions and supplied a separate dictionary field. It asked what PDC meant even though the name was present. Use this optional control to try it. It changes the instruction and is excluded from the A–D measurements.

```bash
python3 code/lab.py probe prepare control lookup C
```

![Preliminary test. Check dictionary before reading the model's question. The current code makes control mode explicit.](images/infra-verify-15.png)

*Preliminary test. Check dictionary before reading the model's question. The current code makes control mode explicit.*

What does Comprehend add? Run analysis without generating an answer.

```bash
python3 code/lab.py probe prepare lookup analyze
```

![Comprehend found PDC, MFA and 3x. Lambda assigned HIGH because the text contained URGENTE.](images/infra-verify-16.png)

*Comprehend found PDC, MFA and 3x. Lambda assigned HIGH because the text contained URGENTE.*

Recognizing PDC as an entity does not reveal the system name. For the main test the application substitutes known terms before calling Lite. RULE asks for a faithful summary that preserves unresolved acronyms. A, B, C and D share this instruction.

```bash
python3 code/lab.py probe prepare lookup expand C
```

![Find Portal de Desenvolvimento Corporativo in expanded. Check that C kept it.](images/infra-verify-17.png)

*Find Portal de Desenvolvimento Corporativo in expanded. Check that C kept it.*

Now add entities, sentiment, priority and a Micro summary. D keeps the expanded ticket alongside the summary, so generating a summary can increase total tokens.

```bash
python3 code/lab.py probe prepare lookup expand analyze rewrite D
```

![Compare micro.text and D.text. Each call records its own usage.](images/infra-verify-18.png)

*Compare micro.text and D.text. Each call records its own usage.*

### 6. Run the Step Functions experiment

![Four inputs for the same Nova Lite. Only D also invokes Nova Micro.](architecture/3-en.png)

*Four inputs for the same Nova Lite. Only D also invokes Nova Micro.*

1. **A** gets the original message including the signature.
2. **B** gets cleaned text.
3. **C** gets text with known acronyms expanded.
4. **D** gets C with metadata and a summary. The model never sees the previous answers.

Open workflow.json and follow StartAt and Next. The command replaces ACCOUNT_ID with your account and assigns ContextPilotFlow. The 240-second timeout applies to the whole run. Retry uses exponential backoff with jitter for two Lambda failure categories. It does not catch every underlying Bedrock error.

```bash
python3 code/lab.py flow
```

![In Step Functions → State machines, find ContextPilot, Standard, Active.](images/infra-console-19.png)

*In Step Functions → State machines, find ContextPilot, Standard, Active.*

Start both tests in CloudShell so their identifiers are saved locally in .ticket and .unknown. Wait for Active if you just created the workflow. The second file changes only PDC to ZQX.

```bash
python3 code/lab.py run ticket
python3 code/lab.py run unknown
```

Open **ContextPilot → Executions** and refresh. For an extra manual test choose **Start execution** and paste [ticket.json](samples/ticket.json) into Input. This starts another billed run and leaves the local identifiers unchanged.

![The ticket and unknown prefixes identify the two cases. Check for Succeeded.](images/infra-console-20.png)

*The ticket and unknown prefixes identify the two cases. Check for Succeeded.*

Open the ticket execution. In **Graph view**, follow Clean through Assisted. The Lambda icons represent the same function with different actions.

![The graph shows the execution path. Scroll for the remaining tasks.](images/infra-console-21.png)

*The graph shows the execution path. Scroll for the remaining tasks.*

Switch to **Table view**. Select Clean and expand **State output**. Collapse State input for more room.

![Clean keeps the original for Raw and prepares cleaned text for Normalized.](images/infra-console-22.png)

*Clean keeps the original for Raw and prepares cleaned text for Normalized.*

Open Dictionary. The history includes A and B because the workflow accumulates evidence. Lambda selects only the fields needed for each inference.

![Scroll down to dictionary and check both definitions.](images/infra-console-23.png)

*Scroll down to dictionary and check both definitions.*

In Expand find expanded and unknown. The first contains the revised sentence. The second flags terms for human review.

![Inspect expansion before evaluating the model.](images/infra-console-24.png)

*Inspect expansion before evaluating the model.*

Select Enriched. Compare C with the text from Expand and check for all three attempts.

![Enriched calls Lite without the summary step.](images/infra-console-25.png)

*Enriched calls Lite without the summary step.*

Finally open Comprehend, Summarize and Assisted. Compare task durations. Under **Execution input and output**, find D at the bottom of the output.

![Assisted gets the metadata and summary. Task time includes function execution.](images/infra-console-26.png)

*Assisted gets the metadata and summary. Task time includes function execution.*

### 7. Which version would you choose?

The result commands read existing executions without starting new inference. If you see RUNNING, wait and query again.

```bash
python3 code/lab.py result ticket
```

![PDC · Compare system name, attempts and token counts across versions.](images/infra-verify-27.png)

*PDC · Compare system name, attempts and token counts across versions.*

| Variant | Input / output | Call time | What the analyst received |
|---|---|---|---|
| A | 97 / 18 | 386 ms | PDC without the attempt count |
| B | 89 / 29 | 348 ms | PDC and three attempts |
| C | 97 / 37 | 344 ms | Full name and three attempts |
| D · Micro | 67 / 36 | 370 ms | Intermediate summary |
| D · Lite | 162 / 43 | 512 ms | Full name, acronyms and three attempts |

The full workflow took 4.223 seconds to compare all variants sequentially. The table measures individual Converse calls from Lambda. The earlier probes show separate calls. A single observation cannot rank model speed.

D consumed **229 input and 79 output tokens** across two models. Price each model separately, then include Comprehend and infrastructure. A combined token count is not a bill.

```bash
python3 code/lab.py result unknown
```

![ZQX remained in all four responses. Only MFA was found in the glossary.](images/infra-verify-28.png)

*ZQX remained in all four responses. Only MFA was found in the glossary.*

Open unknown in the output. If ZQX appears, ask the system owner to confirm its meaning before assignment. The workflow records uncertainty without opening an approval task. This full run took 3.165 seconds.

To inspect logs, open **CloudWatch → Log groups → /aws/lambda/ContextPilot** or use this filter. Lambda records each final answer's metrics without including the ticket in that line.

```bash
aws logs filter-log-events --log-group-name /aws/lambda/ContextPilot --filter-pattern '"variant"' --query 'events[].message' --output text
```

![Probes appear here too. Use execution history to isolate one run.](images/infra-verify-29.png)

*Probes appear here too. Use execution history to isolate one run.*

### 8. Remove resources and verify cleanup

Verify the region, account and both runs. In Executions check that nothing is running. Continue only if you created all listed resources for this exercise.

```bash
for f in .ticket .unknown; do aws stepfunctions describe-execution --execution-arn "$(cat $f)" --query '[name,status,startDate,stopDate]' --output table; done
python3 code/lab.py check
```

![Both runs finished and all four resources still exist.](images/infra-cleanup-30.png)

*Both runs finished and all four resources still exist.*

In CloudShell remove the workflow first. Then remove the function, logs and table with its synthetic items.

```bash
SM=$(aws stepfunctions list-state-machines --query "stateMachines[?name=='ContextPilot'].stateMachineArn | [0]" --output text)
aws stepfunctions delete-state-machine --state-machine-arn "$SM"
aws lambda delete-function --function-name ContextPilot
aws logs delete-log-group --log-group-name /aws/lambda/ContextPilot
aws dynamodb delete-table --table-name ContextPilot --query TableDescription.TableStatus
```

![DELETING means removal has started. Check inventory next.](images/infra-cleanup-31.png)

*DELETING means removal has started. Check inventory next.*

```bash
python3 code/lab.py check
```

![The state machine still appeared initially. Wait and repeat only the check.](images/infra-cleanup-32.png)

*The state machine still appeared initially. Wait and repeat only the check.*

```bash
python3 code/lab.py check
for n in Worker Flow; do aws iam get-role --role-name ContextPilot$n --query Role.RoleName; done
```

![Four empty lists. The roles remain available for future tests.](images/infra-cleanup-33.png)

*Four empty lists. The roles remain available for future tests.*

The administrator retained the group and policies for reuse. Review unused access. Deletion does not immediately erase service-retained history. If you have no changes to keep, check the directory and remove the CloudShell copy.

```bash
git status --short
cd ~
rm -ri -- hands-on-bedrock-context-enrichment
```

## Troubleshooting

- **AccessDenied** creating the function or workflow. Check iam:PassRole on the caller. For errors inside a task check ContextPilotWorker and regional model access.
- **ConditionalCheckFailedException** during seed. Inspect existing items before retrying. The condition prevents overwriting definitions.
- **FAILED**. Open Events and inspect the first failed task. If .ticket is missing, open the execution directly in the console.

## Exam tips

- Lambda handles predictable formatting rules. Internal terms need a trusted source. For entities and sentiment check [Comprehend language support](https://docs.aws.amazon.com/comprehend/latest/dg/supported-languages.html).
- A lightweight model can summarize long text. Measure the whole chain and check retained facts. Here the summary supplemented the ticket instead of replacing it.

## Summary and conclusion

For this ticket we would choose C. With the same 97 input tokens as A, the analyst received the portal name and learned that the employee had tried three times. D also retained the acronyms, useful if the team searches tickets by code.

ZQX shows the limits of this approach. The rule only recognizes two to five uppercase letters and handles a specific Portuguese phrase. Before production use, test ambiguous abbreviations, lowercase text and negations. Send unresolved terms for review.
