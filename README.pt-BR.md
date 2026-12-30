# Hands-on | Enriquecimento de prompts com AWS Lambda, Amazon Comprehend e Amazon Bedrock
[English](README.md) · **ContextPilot** · AIP-C01 · Skill 1.3.4

Quem trabalha no suporte aprende rápido as siglas da empresa. Para quem acaba de chegar, até um chamado curto pode exigir uma consulta ao catálogo de sistemas.

Um assistente que resume chamados enfrenta o mesmo problema. Ele pode escrever uma frase impecável e ainda deixar a equipe sem saber qual sistema falhou. Em que momento vale acrescentar contexto?

Vamos acompanhar uma mensagem pelo console da AWS e comparar quatro respostas do mesmo modelo. Antes de olhar os tokens, confira se cada resumo identifica o sistema e preserva as tentativas de acesso.

## Conhecendo o ContextPilot

O ContextPilot é um fluxo de triagem para uma equipe fictícia de TI. O analista precisa identificar o sistema antes de encaminhar o chamado. Esta é a mensagem que ele recebeu.

> URGENTE!!! Meu acesso ao PDC parou de funcionar depois da atualização do MFA. Já tentei 3x!!!
>
> Enviado do meu iPhone

Aqui, PDC significa **Portal de Desenvolvimento Corporativo**. Será que retirar a assinatura ajuda a descobrir isso? Vamos repetir o teste com ZQX, uma sigla que ninguém cadastrou. O exercício termina na revisão humana. Nenhum acesso será alterado.

## Orquestração com Step Functions Standard e Lambda

![O caminho de um chamado até os registros de execução.](architecture/1-pt.png)

*O caminho de um chamado até os registros de execução.*

1. Você inicia uma execução no CloudShell, o terminal do navegador.
2. O Step Functions executa nove tarefas em sequência. Cada uma recebe a saída anterior.
3. Uma função Lambda interpreta o campo `action` de cada tarefa e devolve os dados atualizados.
4. A função registra tokens, latência e motivo de parada no CloudWatch Logs. O histórico do fluxo contém o chamado completo. Use dados fictícios.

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

## Pré-requisitos

- Entre no console com uma identidade de laboratório. Selecione **US East (N. Virginia)**, us-east-1. Reserve 45 a 60 minutos.
- Use CloudShell padrão com armazenamento persistente e acesso ao GitHub. Git, Python, boto3 e AWS CLI já estão disponíveis. Não é preciso instalar nada localmente.
- Confirme no catálogo do Bedrock que pode usar Nova Lite e Nova Micro v1 sob demanda na região. Confira suas cotas de inferência e de concorrência da Lambda. Separe uma conta de teste sem recursos chamados ContextPilot.

**Estimativa para us-east-1 em 30/12/2026** · Menos de US$ 1 para as duas execuções curtas e os testes indicados. Confira os preços de [inferência](https://aws.amazon.com/bedrock/pricing/), [análise de texto](https://aws.amazon.com/comprehend/pricing/) e [transições](https://aws.amazon.com/step-functions/pricing/). Repetições, logs e armazenamento aumentam o custo.

## Conhecendo a estrutura do projeto

📂 **hands-on-bedrock-context-enrichment** · O clone só baixa arquivos. Abra estes antes de executar os comandos.

- 📁 samples/ reúne [ticket.json](samples/ticket.json), unknown.json, prepare.json e terms.json.
- 📄 [worker.py](code/worker.py) é o código que roda na Lambda.
- 📄 [workflow.json](code/workflow.json) define a sequência de ações.
- 📄 [lab.py](code/lab.py) prepara os recursos por etapa e consulta resultados. [access.py](code/access.py) é exclusivo do administrador.

## ☁️ O que vamos criar?

| Serviço | Nome | Para que serve |
|---|---|---|
| Papéis IAM | ContextPilotWorker, ContextPilotFlow | O primeiro permite à Lambda consultar a tabela, analisar o chamado, invocar os modelos e gravar logs. O segundo permite ao fluxo chamar a função. |
| Grupo e política IAM | ContextPilotOperators, ContextPilotConsole | Permitem ao aluno operar o lab e passar os papéis aos serviços correspondentes. |
| DynamoDB | ContextPilot | Uma linha por sigla. |
| AWS Lambda | ContextPilot | Uma função Python executa as nove tarefas. |
| CloudWatch Logs | /aws/lambda/ContextPilot | Guarda os registros por um dia. |
| Step Functions | ContextPilot | Máquina de estados Standard para comparar as respostas. |

## Passo a passo

### 1. Prepare o acesso e abra o CloudShell

**Administrador, uma vez por conta de teste.** Revise o script antes de executar. Ele cria um grupo novo, os dois papéis e as políticas inline, e adiciona um usuário IAM existente. As permissões de listagem podem mostrar outros nomes na conta. Se o grupo já existe, confira os acessos antes de reutilizar. Para acesso federado, adapte a política ao conjunto de permissões. Substitua YOUR_LAB_USER.

```bash
curl -fsSLo cp-access.py https://raw.githubusercontent.com/higorbarbosa/hands-on-bedrock-context-enrichment/main/code/access.py
cat cp-access.py
python3 cp-access.py YOUR_LAB_USER
```

**Aluno.** Abra o ícone do CloudShell na barra superior. O terminal usa a sessão do console. Se ele abrir em outra pasta ao voltar de uma etapa, entre novamente na pasta do projeto. Execute os blocos uma linha por vez.

```bash
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
cd ~
git clone --depth 1 https://github.com/higorbarbosa/hands-on-bedrock-context-enrichment.git
cd hands-on-bedrock-context-enrichment
```

A consulta abaixo apenas lista recursos.

```bash
python3 code/lab.py check
```

![Antes de começar, procure quatro listas vazias. Se algum nome estiver ocupado, pare.](images/infra-verify-01.png)

*Antes de começar, procure quatro listas vazias. Se algum nome estiver ocupado, pare.*

Confira as amostras e os papéis. A versão final também inclui prepare.json para o teste manual.

```bash
ls code samples
cat samples/ticket.json samples/terms.json
for n in Worker Flow; do aws iam get-role --role-name ContextPilot$n --query Role.RoleName; done
```

![O aluno precisa dos dois papéis antes de criar a função e o fluxo.](images/infra-verify-02.png)

*O aluno precisa dos dois papéis antes de criar a função e o fluxo.*

### 2. Monte o dicionário no DynamoDB

Abra **DynamoDB → Tables → Create table**. Digite ContextPilot e use **term**, String, como Partition key. Cada sigla é única, por isso deixe Sort key em branco. Com uma chave de ordenação, a leitura por term sozinho falharia.

![Mantenha Default settings e confirme a capacidade On-demand.](images/infra-create-03.png)

*Mantenha Default settings e confirme a capacidade On-demand.*

Clique em **Create table**. Aguarde a criação antes de gravar itens.

![Creating indica que a tabela ainda está sendo preparada.](images/infra-create-04.png)

*Creating indica que a tabela ainda está sendo preparada.*

Atualize a lista e procure a chave term (S).

![Active indica que a tabela está disponível.](images/infra-create-05.png)

*Active indica que a tabela está disponível.*

Abra **ContextPilot → Explore table items**. O Scan lê a tabela. Aqui são poucos itens. Para consultar uma sigla específica, a função usará GetItem.

![Zero itens é o resultado esperado antes da carga.](images/infra-console-06.png)

*Zero itens é o resultado esperado antes da carga.*

### 3. Carregue os termos e crie a Lambda

No CloudShell, leia as seções seed e function de lab.py. A primeira grava quatro itens com uma condição que impede sobrescritas. A segunda cria o grupo de logs, compacta worker.py e associa ContextPilotWorker. Execute uma vez. Não use o comando table se já criou a tabela no console.

```bash
python3 code/lab.py seed
python3 code/lab.py function
```

![Confira as quatro definições e a confirmação de função ativa.](images/infra-create-07.png)

*Confira as quatro definições e a confirmação de função ativa.*

Volte ao explorador e clique em **Run**. O preenchimento do dicionário por si só não invoca o Bedrock.

![Confira as colunas term e meaning nos quatro itens.](images/infra-console-08.png)

*Confira as colunas term e meaning nos quatro itens.*

Abra PDC. É aqui que a equipe pode corrigir uma definição sem alterar o código. Volte sem salvar.

![O nome oficial vem do atributo meaning.](images/infra-console-09.png)

*O nome oficial vem do atributo meaning.*

### 4. Teste uma ação pelo console da Lambda

Em **Lambda → Functions → ContextPilot → Configuration → General configuration**, confira o tempo máximo de uma chamada. O fluxo inteiro terá outro limite.

![Uma invocação dispõe de 256 MB e 30 segundos.](images/infra-console-10.png)

*Uma invocação dispõe de 256 MB e 30 segundos.*

Abra **Test → Create new event**. Mantenha o evento privado. Não é preciso salvar o evento.

![Use a opção de criar um evento de teste.](images/infra-console-11.png)

*Use a opção de criar um evento de teste.*

Substitua todo o **Event JSON** por [prepare.json](samples/prepare.json). O campo action escolhe a rotina. Em data está o chamado que ela recebe.

![O evento direto da Lambda tem dois campos externos. A entrada do fluxo usa apenas ticket.](images/infra-console-12.png)

*O evento direto da Lambda tem dois campos externos. A entrada do fluxo usa apenas ticket.*

Clique em **Test → Details**. Compare ticket e clean. A regra tira a assinatura e reduz as exclamações. O texto original continua disponível para a comparação.

![A etapa prepare não chama modelos nem consulta o banco.](images/infra-console-13.png)

*A etapa prepare não chama modelos nem consulta o banco.*

### 5. Descubra quando o contexto faz diferença

![Serviços chamados pelo código da função em diferentes etapas.](architecture/2-pt.png)

*Serviços chamados pelo código da função em diferentes etapas.*

1. A Lambda limpa o texto e identifica sequências de duas a cinco letras maiúsculas.
2. GetItem procura cada termo na tabela. O código preserva termos ausentes.
3. O Comprehend lê o texto limpo em português e identifica entidades e sentimento.
4. A função chama o [Converse](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-call.html) do Bedrock. Micro resume na variante D. Lite redige a resposta nas quatro variantes.

No CloudShell, probe invoca a função uma vez por ação, passando a saída de uma para a próxima. Cada teste começa do chamado original. A partir daqui há inferência cobrada. Compare primeiro o texto bruto e o limpo.

```bash
python3 code/lab.py probe prepare A B
```

![A limpeza reduziu a entrada de 97 para 89 tokens. As duas respostas ainda usam PDC.](images/infra-verify-14.png)

*A limpeza reduziu a entrada de 97 para 89 tokens. As duas respostas ainda usam PDC.*

**Um teste que falhou.** Na primeira tentativa, pedimos ao modelo que solicitasse esclarecimento se faltasse uma definição. Enviamos o dicionário como campo separado. A resposta perguntou o significado de PDC mesmo com o nome ali. Para reproduzir a tentativa, use o controle opcional abaixo. Ele muda a instrução e fica fora das medições A–D.

```bash
python3 code/lab.py probe prepare control lookup C
```

![Teste preliminar. Confira dictionary antes de ler a pergunta do modelo. A versão atual explicita o modo control.](images/infra-verify-15.png)

*Teste preliminar. Confira dictionary antes de ler a pergunta do modelo. A versão atual explicita o modo control.*

Que informação o Comprehend acrescenta? Execute a análise sem gerar uma resposta.

```bash
python3 code/lab.py probe prepare lookup analyze
```

![O Comprehend encontrou PDC, MFA e 3x. A regra da Lambda atribuiu HIGH por causa de URGENTE.](images/infra-verify-16.png)

*O Comprehend encontrou PDC, MFA e 3x. A regra da Lambda atribuiu HIGH por causa de URGENTE.*

Reconhecer PDC como entidade não revela o nome do sistema. Para o teste principal, a aplicação substitui as siglas conhecidas antes de chamar o Lite. A instrução RULE pede um resumo fiel e a preservação de siglas sem definição. Ela será igual em A, B, C e D.

```bash
python3 code/lab.py probe prepare lookup expand C
```

![Em expanded, procure Portal de Desenvolvimento Corporativo. Veja se C manteve o nome.](images/infra-verify-17.png)

*Em expanded, procure Portal de Desenvolvimento Corporativo. Veja se C manteve o nome.*

Agora acrescente as entidades, o sentimento, a prioridade e o resumo do Micro. A variante D mantém o texto expandido junto com o resumo. Por isso, gerar o resumo pode aumentar o total de tokens.

```bash
python3 code/lab.py probe prepare lookup expand analyze rewrite D
```

![Compare micro.text e D.text. Cada chamada registra o próprio consumo.](images/infra-verify-18.png)

*Compare micro.text e D.text. Cada chamada registra o próprio consumo.*

### 6. Execute o experimento no Step Functions

![Quatro entradas para o mesmo Nova Lite. Só D também invoca o Nova Micro.](architecture/3-pt.png)

*Quatro entradas para o mesmo Nova Lite. Só D também invoca o Nova Micro.*

1. **A** recebe a mensagem original, inclusive a assinatura.
2. **B** recebe o texto limpo.
3. **C** recebe o texto com os termos conhecidos por extenso.
4. **D** recebe C com metadados e resumo. O modelo não recebe as respostas anteriores.

Abra workflow.json e procure StartAt e Next. O comando abaixo substitui ACCOUNT_ID pela sua conta e associa ContextPilotFlow. O limite de 240 segundos vale para o conjunto. A política Retry usa espera exponencial com jitter em duas categorias de falha da Lambda. Ela não trata todos os erros internos do Bedrock.

```bash
python3 code/lab.py flow
```

![Em Step Functions → State machines, procure ContextPilot, Standard, Active.](images/infra-console-19.png)

*Em Step Functions → State machines, procure ContextPilot, Standard, Active.*

Inicie os dois testes pelo CloudShell para salvar os identificadores nos arquivos locais .ticket e .unknown. Se acabou de criar o fluxo, aguarde Active. O segundo arquivo troca apenas PDC por ZQX.

```bash
python3 code/lab.py run ticket
python3 code/lab.py run unknown
```

Abra **ContextPilot → Executions** e atualize. Para uma tentativa extra pela interface, escolha **Start execution** e cole [ticket.json](samples/ticket.json) em Input. Isso inicia outra execução cobrada e não atualiza os identificadores locais.

![Os prefixos ticket e unknown distinguem os dois casos. Confirme Succeeded.](images/infra-console-20.png)

*Os prefixos ticket e unknown distinguem os dois casos. Confirme Succeeded.*

Abra a execução ticket. Em **Graph view**, siga o caminho de Clean a Assisted. Os ícones da Lambda correspondem à mesma função com ações diferentes.

![O gráfico mostra a sequência executada. Role para ver as demais tarefas.](images/infra-console-21.png)

*O gráfico mostra a sequência executada. Role para ver as demais tarefas.*

Passe para **Table view**. Selecione Clean e expanda **State output**. Recolha State input para ganhar espaço.

![Clean mantém o original para Raw e prepara o texto para Normalized.](images/infra-console-22.png)

*Clean mantém o original para Raw e prepara o texto para Normalized.*

Abra Dictionary. O histórico inclui A e B porque o fluxo acumula evidências. A função seleciona somente os campos necessários para cada inferência.

![Role a saída até dictionary e confira as duas definições.](images/infra-console-23.png)

*Role a saída até dictionary e confira as duas definições.*

Em Expand, procure expanded e unknown. O primeiro contém a frase revisada. O segundo permite identificar termos que precisam de revisão humana.

![Confira a expansão antes de avaliar o modelo.](images/infra-console-24.png)

*Confira a expansão antes de avaliar o modelo.*

Clique em Enriched. Compare o campo C com o texto de Expand e confira se as três tentativas aparecem.

![Enriched chama o Lite sem passar pela etapa de resumo.](images/infra-console-25.png)

*Enriched chama o Lite sem passar pela etapa de resumo.*

Por fim, abra Comprehend, Summarize e Assisted. Compare os tempos por tarefa. Em **Execution input and output**, procure D no fim da saída.

![Assisted recebe os metadados e o resumo. O tempo da tarefa inclui a execução da função.](images/infra-console-26.png)

*Assisted recebe os metadados e o resumo. O tempo da tarefa inclui a execução da função.*

### 7. Qual versão você escolheria?

Os comandos result consultam execuções já concluídas. Não disparam outra inferência. Se aparecer RUNNING, aguarde e consulte novamente.

```bash
python3 code/lab.py result ticket
```

![PDC · Compare o nome do sistema, as tentativas e os tokens de cada versão.](images/infra-verify-27.png)

*PDC · Compare o nome do sistema, as tentativas e os tokens de cada versão.*

| Variante | Entrada / saída | Tempo da chamada | O que o analista recebeu |
|---|---|---|---|
| A | 97 / 18 | 386 ms | PDC sem o número de tentativas |
| B | 89 / 29 | 348 ms | PDC e três tentativas |
| C | 97 / 37 | 344 ms | Nome completo e três tentativas |
| D · Micro | 67 / 36 | 370 ms | Resumo intermediário |
| D · Lite | 162 / 43 | 512 ms | Nome completo, siglas e três tentativas |

A execução completa levou 4,223 segundos para comparar todas as variantes em sequência. Os milissegundos da tabela medem cada chamada Converse vista pela função. As capturas dos testes isolados mostram outras chamadas. Uma única amostra não permite classificar a velocidade dos modelos.

D consumiu **229 tokens de entrada e 79 de saída** entre os dois modelos. Para calcular o custo, aplique as tarifas de cada modelo separadamente e inclua o Comprehend e a infraestrutura. Não some o preço de dois modelos como se fosse uma única tarifa.

```bash
python3 code/lab.py result unknown
```

![ZQX permaneceu nas quatro respostas. O dicionário só encontrou MFA.](images/infra-verify-28.png)

*ZQX permaneceu nas quatro respostas. O dicionário só encontrou MFA.*

Abra unknown na saída. Se aparecer ZQX, peça ao responsável pelo sistema que confirme a sigla antes de encaminhar o chamado. O fluxo registra a dúvida, mas não abre uma tarefa de aprovação. O teste completo levou 3,165 segundos.

Para conferir os registros, abra **CloudWatch → Log groups → /aws/lambda/ContextPilot** ou use o filtro abaixo. A função registra os dados de cada resposta final sem incluir o chamado nessa linha.

```bash
aws logs filter-log-events --log-group-name /aws/lambda/ContextPilot --filter-pattern '"variant"' --query 'events[].message' --output text
```

![Os testes isolados também aparecem. Use o histórico da execução para comparar uma única rodada.](images/infra-verify-29.png)

*Os testes isolados também aparecem. Use o histórico da execução para comparar uma única rodada.*

### 8. Remova os recursos e confirme a limpeza

Confira a região, a conta e as duas execuções. Em Executions, confirme que nenhuma está em andamento. Prossiga somente se todos os recursos abaixo foram criados para este exercício.

```bash
for f in .ticket .unknown; do aws stepfunctions describe-execution --execution-arn "$(cat $f)" --query '[name,status,startDate,stopDate]' --output table; done
python3 code/lab.py check
```

![As duas execuções terminaram e os quatro recursos ainda existem.](images/infra-cleanup-30.png)

*As duas execuções terminaram e os quatro recursos ainda existem.*

No CloudShell, retire primeiro o fluxo. Depois remova a função, os registros e a tabela com os dados fictícios.

```bash
SM=$(aws stepfunctions list-state-machines --query "stateMachines[?name=='ContextPilot'].stateMachineArn | [0]" --output text)
aws stepfunctions delete-state-machine --state-machine-arn "$SM"
aws lambda delete-function --function-name ContextPilot
aws logs delete-log-group --log-group-name /aws/lambda/ContextPilot
aws dynamodb delete-table --table-name ContextPilot --query TableDescription.TableStatus
```

![DELETING indica que a exclusão começou. Ainda falta conferir o inventário.](images/infra-cleanup-31.png)

*DELETING indica que a exclusão começou. Ainda falta conferir o inventário.*

```bash
python3 code/lab.py check
```

![A máquina ainda apareceu na primeira consulta. Aguarde e repita apenas a verificação.](images/infra-cleanup-32.png)

*A máquina ainda apareceu na primeira consulta. Aguarde e repita apenas a verificação.*

```bash
python3 code/lab.py check
for n in Worker Flow; do aws iam get-role --role-name ContextPilot$n --query Role.RoleName; done
```

![Quatro listas vazias. Os papéis permanecem para outros testes.](images/infra-cleanup-33.png)

*Quatro listas vazias. Os papéis permanecem para outros testes.*

O administrador também manteve o grupo e as políticas para reutilização. Revise acessos sem uso. A exclusão não apaga imediatamente o histórico retido pelo serviço. Se não tiver alterações a guardar, confira a pasta e remova a cópia do CloudShell.

```bash
git status --short
cd ~
rm -ri -- hands-on-bedrock-context-enrichment
```

## Solução de problemas

- **AccessDenied** ao criar a função ou o fluxo. Confira iam:PassRole no usuário. Se o erro ocorrer dentro de uma tarefa, confira ContextPilotWorker e o acesso regional aos modelos.
- **ConditionalCheckFailedException** durante seed. Confira os itens existentes antes de repetir. A condição evita sobrescrever definições.
- **FAILED**. Abra Events e confira a primeira tarefa com erro. Se .ticket não existir, abra a execução diretamente no console e veja a saída.

## Dicas para o exame

- Regras de formato previsíveis cabem na Lambda. Termos internos exigem uma fonte confiável. Para entidades e sentimento, confira os [idiomas do Comprehend](https://docs.aws.amazon.com/comprehend/latest/dg/supported-languages.html).
- Um modelo leve pode resumir textos longos. Meça a cadeia inteira e confira se os fatos sobreviveram. Aqui o resumo foi acrescentado ao chamado, sem substituí-lo.

## Resumo e conclusão

Para encaminhar este chamado, escolheríamos C. Com os mesmos 97 tokens de entrada de A, o analista recebeu o nome do portal e soube que o funcionário já havia tentado três vezes. D preservou também as siglas, algo útil se a equipe pesquisa chamados por código.

O caso ZQX mostra o limite dessa abordagem. A regra procura apenas siglas maiúsculas de duas a cinco letras e trata uma construção específica em português. Antes de usar o fluxo em produção, teste abreviações ambíguas, letras minúsculas e frases negadas. Quando faltar uma definição, encaminhe a dúvida para revisão.
