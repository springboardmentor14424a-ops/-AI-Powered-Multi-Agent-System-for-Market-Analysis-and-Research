import server
import supervisor

output = supervisor.run_supervisor("NOTREAL123.NS", "NSE", "", on_progress=lambda rows: None)

print("Overall status:", output["report"]["overall_status"])

for section in output["report"]["sections"].values():
    print(section["agent"], "|", section["status"], "| attempts:", section["attempts"],
          "|", section.get("reason", ""))
    