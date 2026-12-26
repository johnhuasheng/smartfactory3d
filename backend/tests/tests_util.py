from conftest import Sim


def measured(path):
    s = Sim(path)
    s.start()
    s.run(400)
    s.r.db.flush()
    out = [(r["dev"], r["result"], round(r["t_out"] - r["t_in"], 3)) for r in s.r.db.query("SELECT * FROM parts ORDER BY sn")]
    s.r.db.close()
    assert len(out) > 15
    return out
