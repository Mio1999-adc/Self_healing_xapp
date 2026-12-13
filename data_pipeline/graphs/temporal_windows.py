"""Causal time-window indices that never cross independent cases or gaps."""


def windows(times, length, stride, expected_interval=1):
    if any(isinstance(v,bool) or not isinstance(v,int) or v<=0 for v in (length,stride,expected_interval)):
        raise ValueError('length, stride and expected interval must be positive integers')
    previous=None
    for t in times:
        if isinstance(t,bool) or not isinstance(t,int) or (previous is not None and t<=previous):
            raise ValueError('timestamps must be strictly increasing integer seconds')
        previous=t
    for start in range(0,len(times)-length+1,stride):
        end=start+length-1
        if all(times[i+1]-times[i]==expected_interval for i in range(start,end)):
            yield {'start_index':start,'end_index':end,'start_time':times[start],
                   'reference_time':times[end], 'length':length}
