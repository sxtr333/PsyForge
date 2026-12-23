"""A bounded response to public signals, separate from the model's reported mood."""
from math import hypot, exp
from copy import deepcopy

CHANNELS=('distance','gaze','motion')
TASK=('Ты участник наблюдения. Названий ролей и истории ты не знаешь. '
      'Опиши своё ощущение и выбери движение относительно объекта внимания. '
      'Напряжение и готовность к контакту заданы от 0 до 100. Не придумывай биографию. '
      'Метка может быть перемещена к себе.')


def bound(x):
    return round(max(0,min(100,x)),2)


def aliases(scene):
    # Names are never a sort key. Co-located figures are invalid.
    ordered=sorted(scene,key=lambda k:(scene[k]['x'],scene[k]['z']))
    if len(set((scene[k]['x'],scene[k]['z']) for k in scene))!=len(scene):
        raise ValueError('Совпали позиции')
    return {k:'Участник '+str(i+1) for i,k in enumerate(ordered)}


def movement(action):
    return {'Подойти':1,'Отойти':-1}.get(action,0)


def observe(scene,aliases,who,previous,actions,channels=CHANNELS):
    body=scene[who]
    target=body['look']
    other=scene[target]
    # Only realised actions from the preceding wave are public.
    signals=dict(distance=round(hypot(body['x']-other['x'],body['z']-other['z']),3),
                 gaze=other['look']==who,motion=movement(actions.get(target)))
    signals={k:v for k,v in signals.items() if k in channels}
    before=previous or dict(tension=35.,contact=50.)
    proximity=max(-1,min(1,(1.45-signals.get('distance',1.45))/.75))
    mutual=int(signals.get('gaze',False))
    motion=signals.get('motion',0)
    # Pull towards baseline and combine independent distance, gaze and action cues.
    changes=dict(inertia=round(.35*(35-before['tension']),2),distance=round(14*proximity,2),
                 gaze=6*mutual,motion=round((9+5*proximity)*motion,2))
    tension=bound(before['tension']+sum(changes.values()))
    contact=bound(50+.60*(before['contact']-50)+10*mutual+7*motion-.32*(tension-35))
    # A prior about the other person's movement, computed before any current proposal.
    logit=-1.6+.035*(tension-35)-.016*(contact-50)+.77*proximity-.60*motion+.20*mutual
    return dict(alias=aliases[who],before=before.copy(),state=dict(tension=tension,contact=contact),
                signals=signals,contributions=changes,
                hypothesis=dict(alias=aliases[target],probability=round(1/(1+exp(-logit)),6)))


def view(reading,memory,*,scene=None,names=None,marker=None):
    """Allowlist, not a redaction of the facilitator's or client's transcript."""
    signals=reading['signals']
    facts={}
    if 'distance' in signals:
        facts['расстояние']=signals['distance']
    if 'gaze' in signals:
        facts['взаимный_взгляд']=signals['gaze']
    if 'motion' in signals:
        facts['прошлое_движение_цели']={1:'подход',-1:'отход',0:'нет сдвига'}[signals['motion']]
    result=dict(внимание=reading['hypothesis']['alias'],мои_ощущения=deepcopy(memory),
                напряжение=reading['state']['tension'],готовность_к_контакту=reading['state']['contact'],
                наблюдения=facts)
    if scene is not None:
        if set(signals)!=set(CHANNELS):
            raise ValueError('Координаты раскрывают скрытые признаки')
        result['места']={names[k]:dict(x=scene[k]['x'],z=scene[k]['z']) for k in names}
        result['метка']=dict(x=marker['x'],z=marker['z'])
    return result


def waves(frames,channels=CHANNELS,verify=False):
    """Retrospective scoring, snapshot precedes each complete round."""
    placed=[f for f in frames if 'figures' in f]
    if not placed:
        return
    scene=placed[0]['figures']
    names=aliases(scene)
    states,actions={},{}
    for start in range(1,len(placed),3):
        group=placed[start:start+3]
        if len(group)!=3 or {f['role'] for f in group}!=set(names):
            raise ValueError('Неполная волна наблюдения')
        predictions={k:observe(scene,names,k,states.get(k),actions,channels) for k in names}
        actions={f['role']:f['action'] for f in group}
        for f in group:
            who=f['role']
            reading=predictions[who]
            if verify and f.get('empathy')!=reading:
                raise ValueError('Состояние не соответствует наблюдениям до движения')
            yield reading,actions[scene[who]['look']]=='Отойти'
            states[who]=reading['state']
        scene=group[-1]['figures']
