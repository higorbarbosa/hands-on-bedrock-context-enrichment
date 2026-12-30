"""Run from repository root in CloudShell. Each command performs one lab step."""
import boto3,json,io,zipfile,sys,time,pathlib
def client(n):return boto3.client(n,region_name='us-east-1')
name='ContextPilot'
lf=client('lambda')
sf=client('stepfunctions')
logs=client('logs')
db=client('dynamodb')
group='/aws/lambda/'+name
account=client('sts').get_caller_identity()['Account']
role='arn:aws:iam::'+account+':role/'+name
arn='arn:aws:states:us-east-1:'+account+':stateMachine:'+name
def read(f):return json.loads(pathlib.Path('samples/'+f+'.json').read_text())
def show(d):print(json.dumps(d,ensure_ascii=False,indent=2,default=str))
cmd=sys.argv[1]
if cmd=='table':
    db.create_table(TableName=name,BillingMode='PAY_PER_REQUEST',KeySchema=[dict(AttributeName='term',KeyType='HASH')],AttributeDefinitions=[dict(AttributeName='term',AttributeType='S')])
    db.get_waiter('table_exists').wait(TableName=name,WaiterConfig={'Delay':2})
    print('ContextPilot ACTIVE · term (String) · PAY_PER_REQUEST')
elif cmd=='seed':
    for k,v in read('terms').items():
        db.put_item(TableName=name,Item={'term':{'S':k},'meaning':{'S':v}},ConditionExpression='attribute_not_exists(term)')
        print(k,'→',v)
elif cmd in ('function','update'):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:z.write('code/worker.py','worker.py')
    if cmd=='update':
        lf.update_function_code(FunctionName=name,ZipFile=buf.getvalue())
        lf.get_waiter('function_updated_v2').wait(FunctionName=name)
        print('ContextPilot updated')
        sys.exit()
    logs.create_log_group(logGroupName=group)
    logs.put_retention_policy(logGroupName=group,retentionInDays=1)
    lf.create_function(FunctionName=name,Role=role+'Worker',Runtime='python3.13',Handler='worker.lambda_handler',Timeout=30,MemorySize=256,Code={'ZipFile':buf.getvalue()})
    lf.get_waiter('function_active_v2').wait(FunctionName=name)
    print(name,'Active · Python 3.13 · 256 MB · 30 s · logs 1 day')
elif cmd=='probe':
    data=read('ticket')
    for action in sys.argv[2:]:
        res=lf.invoke(FunctionName=name,Payload=json.dumps(dict(action=action,data=data)).encode())
        data=json.load(res['Payload'])
        if 'FunctionError' in res:show(data);sys.exit(1)
    show(data)
elif cmd=='flow':
    definition=pathlib.Path('code/workflow.json').read_text().replace('ACCOUNT_ID',account)
    sf.create_state_machine(name=name,roleArn=role+'Flow',definition=definition,type='STANDARD')
    print(name,'Standard · 9 tasks · timeout 240 s')
elif cmd=='run':
    case=sys.argv[2]
    execution=sf.start_execution(stateMachineArn=arn,name=case+'-'+str(int(time.time())),input=json.dumps(read(case)))['executionArn']
    print(execution.split(':')[-1],flush=True)
    pathlib.Path('.'+case).write_text(execution)
elif cmd=='result':
    info=sf.describe_execution(executionArn=pathlib.Path('.'+sys.argv[2]).read_text())
    print(info['status'])
    if info['status']!='SUCCEEDED':sys.exit(info.get('cause','Refresh after a few seconds'))
    data=json.loads(info['output'])
    show({k:v for k,v in data.items() if k not in 'ABCD'})
    for k in 'ABCD':
        v=data[k]
        print(k,v['tokensIn'],'in',v['tokensOut'],'out',v['ms'],'ms',v['stop'],'·',v['text'])
    print('D including Micro:',sum(data[k]['tokensIn'] for k in ('D','micro')),'in',sum(data[k]['tokensOut'] for k in ('D','micro')),'out')
elif cmd=='check':
    for c,op,field,key,target in [(db,'list_tables','TableNames',None,name),(lf,'list_functions','Functions','FunctionName',name),(sf,'list_state_machines','stateMachines','name',name),(logs,'describe_log_groups','logGroups','logGroupName',group)]:
        values=[v[key] if key else v for page in c.get_paginator(op).paginate() for v in page[field]]
        print(target,op,[v for v in values if v==target])
else:sys.exit('table | seed | function | probe ACTION... | flow | run CASE | result CASE | check')
