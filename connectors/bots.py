"""Offline payload generation only. No network, credentials or sending APIs."""
from omniagent.bridge import export


def payload(platform,audit):
    if platform not in ('feishu','wecom','dingtalk'):raise ValueError('platform须为feishu/wecom/dingtalk。')
    raw=export(audit,'markdown')['content'].encode('utf-8')
    limit=1800 if platform=='wecom' else 15000
    text=(raw[:limit-100].decode('utf-8',errors='ignore')+'\n…（内容已截断，完整结果见本地报告）'
          if len(raw)>limit else raw.decode('utf-8'))
    if platform=='feishu':return {'msg_type':'text','content':{'text':text}}
    if platform=='wecom':return {'msgtype':'text','text':{'content':text}}
    if platform=='dingtalk':return {'msgtype':'text','text':{'content':text}}
