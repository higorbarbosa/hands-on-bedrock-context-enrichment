"""Admin only. Create new lab roles and a dedicated group. Never edit existing identities."""
import boto3, json, sys
iam=boto3.client('iam')
account=boto3.client('sts').get_caller_identity()['Account']
r='us-east-1'
def arn(service,path):
    return f'arn:aws:{service}:{r}:{account}:{path}'
fn=arn('lambda','function:ContextPilot')
db=arn('dynamodb','table/ContextPilot')
sm=arn('states','stateMachine:ContextPilot')
ex=arn('states','execution:ContextPilot:*')
logs=arn('logs','log-group:/aws/lambda/ContextPilot')
def allow(service,actions,resource):
    return dict(Effect='Allow',Action=[service+':'+s for s in actions.split()],Resource=resource)
def doc(*rules):
    return json.dumps(dict(Version='2012-10-17',Statement=rules))
roles={'Worker':'lambda','Flow':'states'}
def role(n):return f'arn:aws:iam::{account}:role/ContextPilot{n}'
models=[f'arn:aws:bedrock:{r}::foundation-model/amazon.nova-{m}-v1:0' for m in ('micro','lite')]
worker=doc(allow('bedrock','InvokeModel',models),allow('dynamodb','GetItem',db),
           allow('comprehend','DetectEntities DetectSentiment','*'),
           allow('logs','CreateLogStream PutLogEvents',logs+':*'))
flow=doc(allow('lambda','InvokeFunction',fn))
rules=[allow('dynamodb','ListTables','*'),allow('dynamodb','CreateTable DescribeTable DeleteTable ListTagsOfResource DescribeTimeToLive DescribeContinuousBackups Scan GetItem PutItem',db),
       allow('lambda','ListFunctions','*'),allow('lambda','CreateFunction GetFunction GetFunctionConfiguration InvokeFunction DeleteFunction ListTags GetPolicy ListVersionsByFunction',fn),
       allow('states','ListStateMachines','*'),allow('states','CreateStateMachine DescribeStateMachine StartExecution ListExecutions DeleteStateMachine ListTagsForResource',sm),
       allow('states','DescribeExecution GetExecutionHistory DescribeStateMachineForExecution',ex),
       allow('logs','DescribeLogGroups','*'),allow('logs','CreateLogGroup DeleteLogGroup PutRetentionPolicy DescribeLogStreams GetLogEvents FilterLogEvents',[logs,logs+':*'])]
for n,service in roles.items():
    rules.extend([allow('iam','GetRole',role(n)),dict(allow('iam','PassRole',role(n)),Condition={'StringEquals':{'iam:PassedToService':service+'.amazonaws.com'}})])
if __name__=='__main__':
    if len(sys.argv)!=2:sys.exit('Usage: python3 code/access.py EXISTING_IAM_USERNAME')
    user=sys.argv[1]
    iam.get_user(UserName=user)
    group='ContextPilotOperators'
    iam.create_group(GroupName=group)
    for n,service in roles.items():
        name='ContextPilot'+n
        trust=dict(Effect='Allow',Principal={'Service':service+'.amazonaws.com'},Action='sts:AssumeRole')
        iam.create_role(RoleName=name,AssumeRolePolicyDocument=doc(trust))
        iam.put_role_policy(RoleName=name,PolicyName='ContextPilot',PolicyDocument=worker if n=='Worker' else flow)
        print(name)
    iam.put_group_policy(GroupName=group,PolicyName='ContextPilotConsole',PolicyDocument=doc(*rules))
    iam.add_user_to_group(GroupName=group,UserName=user)
    print(group,user)
