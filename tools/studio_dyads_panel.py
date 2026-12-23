"""Embed only the three verified aggregate reports in the offline panel."""
import json
import re
from tools import studio_dyads as d
from tools import studio_dyads_time as adjusted

from tools import studio_dyads_switch as transitions

JS=d.DOCS.parents[2]/'psyforge/studio/static/research.js'


def data():
    result={}
    for key,path,plan,stamp in (
        ('primary','dyads',d.PLAN,'f9d304c85c39c229ff76e931fae40b374cba28bf4d84bf0a3ccdeb6571d09f60'),
        ('transitions','dyads-switch',transitions.PLAN,'095374d8fbec6b8edeefb38ea59aed3e49cda8e3d58fe8667a29a8fc531f79d9'),
        ('time','dyads-time',adjusted.PLAN,'1d33527f5b13fa5345512087ce2f4ee2c9aab073a58d168e3dd0fb5ff0bd82b7')):
        body=(d.DOCS/(path+'.json')).read_bytes()
        report=json.loads(body)
        if (d.sha256(body).hexdigest()!=stamp or report['archive']!=d.SOURCE or report['plan']!=plan or
                d.sha256((d.DOCS/(path+'-plan.md')).read_bytes()).hexdigest()!=plan):
            raise ValueError('Изменился план или отчёт')
        result[key]=report
    return result


def generated(source):
    raw=json.dumps(data(),separators=(',',':'))
    source,n=re.subn(r'(?m)^const dyadData=.*$',lambda m:'const dyadData='+raw,source)
    if n!=1:
        raise ValueError('Не найдена панель')
    return source


if __name__=='__main__':
    source=JS.read_text()
    result=generated(source)
    if result!=source:
        JS.write_text(result)
