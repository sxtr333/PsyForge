"""Independent binomial calculation for the uniform ten-class design only."""
from functools import lru_cache
from math import exp, fsum, lgamma, log, log1p
from pathlib import Path
import json


@lru_cache(None)
def coeff(n,k):
    return lgamma(n+1)-lgamma(k+1)-lgamma(n-k+1)


def mass(n,p,last):
    if p==0 or p==1:
        return [float(k==n*p) for k in range(last+1)]
    a,b=log(p),log1p(-p)
    return [exp(coeff(n,k)+k*a+(n-k)*b) for k in range(last+1)]


def cdf(n,p,last):
    return min(1.,fsum(mass(n,p,last)))


@lru_cache(None)
def conditional(n):
    # A resample with <= 13/40 correct is a failure, including ties.
    result=[]
    for hits in range(n+1):
        if (hits-1)*40<=13*(n-1):
            result.append(0.)
        else:
            failure=cdf(n,hits/n,13*n//40)
            result.append(cdf(5000,failure,125))
    return result


def exact(n,accuracy):
    return fsum(p*success for p,success in zip(mass(n,accuracy,n),conditional(n)))


if __name__=='__main__':
    path=Path(__file__).resolve().parents[1]/'docs/studio/v7/power-grid.json'
    for row in json.loads(path.read_bytes())['scenarios']:
        if not row['skew']:
            rates=[exact(cell['n'],row['accuracy']) for cell in row['results']]
            print(row['accuracy'],[round(p,5) for p in rates],max(abs(p-c['pass_rate']) for p,c in zip(rates,row['results'])))
