import time

import supervisor

companies = ["RELIANCE.NS", "TCS.NS", "INFY.NS"]
done = 0
total = 0

for ticker in companies:
    start = time.time()
    output = supervisor.run_supervisor(ticker, "NSE", "", on_progress=lambda rows: None)
    seconds = time.time() - start

    sections = output["report"]["sections"].values()
    ok = sum(1 for s in sections if s["status"] == "ok")
    done += ok
    total += len(sections)

    print(f"{ticker}: {seconds:.1f} seconds, {ok} of {len(sections)} agents completed")

print(f"Agent completion rate: {done / total * 100:.0f}%")
