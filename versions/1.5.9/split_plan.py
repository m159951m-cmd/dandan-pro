"""Pure split-entry calculations. No exchange access or order execution."""
from decimal import Decimal, ROUND_FLOOR
D=Decimal
def plan(total_contracts,step,first_price,stop_fraction,direction,filled_price=None,filled_qty=None):
    total,step,price,sl=map(lambda x:D(str(x)),(total_contracts,step,first_price,stop_fraction))
    if direction not in (1,-1) or not all(x.is_finite() for x in (total,step,price,sl)) or min(total,step,price,sl)<=0 or sl>=1:
        raise ValueError('invalid split parameters')
    half=(total/2/step).to_integral_value(rounding=ROUND_FLOOR)*step
    if half<=0 or total%step:raise ValueError('invalid contract step')
    trigger=price*(1-direction*sl)
    if filled_price is None and filled_qty is None:
        return dict(first=half,remaining=total-half,trigger=trigger,stop=trigger,average=price)
    if filled_price is None or filled_qty is None:raise ValueError('fill price and quantity required')
    p,q=D(str(filled_price)),D(str(filled_qty))
    if not p.is_finite() or not q.is_finite() or p<=0 or q<=0 or q>total-half:
        raise ValueError('invalid fill')
    avg=(price*half+p*q)/(half+q)
    return dict(first=half,remaining=total-half,trigger=trigger,average=avg,stop=avg*(1-direction*sl))
