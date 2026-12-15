"""Explicit, reviewable mention spans. Never infer a syndrome from a phrase."""
import re

VERSION='SPAN-01'
GROUPS={
    '饮水偏好':r'(?:偏爱|偏好|喜歡|喜欢|喜|爱|愛|想|愿|常)(?:喝|饮|飲)?(?:温|溫|热|熱|凉|涼|冷|冰)(?:开水|開水|水|饮|飲|茶)?',
    '口渴':r'口干舌燥|口乾舌燥|口渴|口干|口乾|渴欲饮水|渴欲飲水',
    '寒热感受':r'手脚冰凉|手腳冰涼|畏寒|怕冷|恶寒|惡寒|发热|發熱|怕热|怕熱|潮热|潮熱',
    '出汗':r'盗汗|盜汗|自汗|出汗|多汗',
    '睡眠':r'难以入睡|難以入睡|失眠|早醒|易醒|多梦|多夢',
    '食欲':r'食欲不振|食慾不振|纳差|納差|胃口差|食欲下降|食慾下降',
    '精神':r'疲倦|乏力|疲劳|疲勞|气短|氣短',
}
PATTERN=re.compile('|'.join('(?P<k%d>%s)'%(i,r) for i,r in enumerate(GROUPS.values())))
def extract(text):
    spans=[]
    for clause in re.finditer(r'[^，,。；;！!？?\n]+',text):
        s=clause.group()
        prev=0
        for match in PATTERN.finditer(s):
            start=clause.start()+match.start()
            before=s[prev:match.start()]
            prev=match.end()
            flags=[]
            if re.search('家人|母亲|母親|父亲|父親|家族|父母|同学|同學',s):
                flags.append('非本人待核')
            if re.search('曾经|曾經|以往|既往|前些天|以前|过去|過去|去年|曾有',s[:match.start()]):
                flags.append('既往')
            if re.search('否认|否認|没有|沒有|未见|未見|未诉|未訴|无|無|不再|不|沒|没|未',before[-7:]):
                flags.append('否定线索')
            if re.search('可能|似乎|偶尔|偶爾|不确定|不確定|不详|不詳|未问|未問|有无|有無',s) or text[clause.end():clause.end()+1] in ('?','？'):
                flags.append('待确认')
            spans.append(dict(category=list(GROUPS)[int(match.lastgroup[1:])],hit=match.group(),start=start,
                              end=start+len(match.group()),clause=s,offset=clause.start(),
                              flags=flags or ['原文提及']))
    return spans
