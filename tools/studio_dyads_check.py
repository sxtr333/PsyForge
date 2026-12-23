"""Optional check using synthetic data and NumPy. No research files required."""
from tools import studio_dyads as d, studio_dyads_time as time, studio_dyads_switch as switch


def check():
    import numpy as np
    sample=np.random.default_rng(74522).integers(0,2,(64,2,48)).astype(float)
    tr,te=d.split()
    modified=sample.copy()
    # Withhold the first target and every later value in the entire test set.
    modified[te,:,6:]=1-modified[te,:,6:]
    for pred in (d.design,switch.predictors):
        np.testing.assert_array_equal(pred(sample)[:,0],pred(modified)[:,0])
    x=d.design(sample)
    x2=d.design(modified)
    for ids in d.COLUMNS.values():
        def first(data,z):
            return d.predict(z[tr][:,:,ids],data[tr,1,6:],z[te][:,:,ids])[:,0]
        np.testing.assert_allclose(first(sample,x),first(modified,x2),atol=1e-12,rtol=0)
    before=time.forecast(sample)
    for name,p in time.forecast(modified).items():
        np.testing.assert_allclose(before[name][...,0],p[...,0],rtol=0,atol=1e-12)
    _,test=next(switch.blocks())
    modified=sample.copy()
    modified[test,:,20:]=1-modified[test,:,20:]
    before=switch.forecasts(sample)
    for name,p in switch.forecasts(modified).items():
        np.testing.assert_allclose(before[name][test,:15],p[test,:15],rtol=0,atol=1e-12)
    assert switch.top_fifth(np.ones(5),np.array([1,1,0,0,0]))==(1,.4)
    for invalid in (np.nan,2):
        bad=sample.copy()
        bad[1,0,-1]=invalid
        try:
            d.design(bad)
        except ValueError:
            continue
        raise AssertionError('Принят неверный код')
    print('PASS dyads · future masking, cohort split, ties and invalid inputs')


if __name__=='__main__':
    check()
