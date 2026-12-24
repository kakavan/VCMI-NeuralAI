"""Validate saved phase keys before scheduling unfinished SEARCH051 work."""


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def phases(job, all_actions=True):
    pilot = job['pilot']
    require(len(pilot) == len(set(pilot)) and set(pilot) <= set(job['ids']), 'pilot inventory')
    return [('pilot', pilot), ('repeat', pilot), ('screen', sorted(set(job['ids']) - set(pilot)) if all_actions else [])]


def validate_rows(jobs, rows, verify, signature, all_actions=True):
    """Require a prefix of completed batches; order within a batch may vary."""
    done = set()
    offset = 0
    for i, job in enumerate(jobs):
        refs = {}
        for phase, actions in phases(job, all_actions):
            for start in range(0, len(actions), 8):
                allowed = set(actions[start:start+8])
                batch = rows[offset:offset+len(allowed)]
                for row in batch:
                    aid = row['action']
                    key = (i, phase, aid)
                    require(row['root'] == i and row['phase'] == phase and aid in allowed and key not in done, 'saved phase order/duplicate')
                    verify(row, job)
                    sig = signature(row['result'])
                    if phase == 'repeat':
                        require(aid in refs and refs[aid] == sig, 'saved repeat mismatch')
                    else:
                        refs[aid] = sig
                    done.add(key)
                offset += len(batch)
                if len(batch) != len(allowed):
                    require(offset == len(rows), 'saved batch coverage')
                    return done
    require(offset == len(rows), 'extra saved rows')
    return done
