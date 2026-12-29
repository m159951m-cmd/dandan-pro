"""Classic USDT account observations. All session boundaries are KST."""
from rules import day
from math import isfinite

def record(data, account, at):
    try:
        total = float(account['total'])
        floating = float(account['unrealised_pnl'])
    except (KeyError, TypeError, ValueError):
        return
    if not isfinite(total + floating):
        return
    point = [at, total + floating, total, floating]
    history = data.setdefault('equityHistory', [])
    if history and at < history[-1][0]:
        return
    if not history:
        data['equityOrigin'] = point
    if not history or day(history[-1][0]) != day(at):
        data['equityMorning'] = point
    if history and history[-1][0] // 3600 == at // 3600:
        history[-1] = point
    else:
        history.append(point)
        del history[:-2160]

def stats(data, extra, t):
    today = day(t)
    trades = [r for b in data['bots'].values() for r in b['hist']]
    net = sum(r['net'] for r in trades + list(extra) if day(r['end']) == today)
    points = data.get('equityHistory', [])
    out = dict(today=net, points=points)
    if points:
        last = points[-1]
        start = data.get('equityOrigin', points[0])
        morning = data.get('equityMorning', last)
        out.update(value=last[1], floating=last[3], change=last[1]-start[1], start=start, at=last[0])
        if day(morning[0]) == today:
            out.update(delta=last[1]-morning[1], since=morning[0])
    return out
