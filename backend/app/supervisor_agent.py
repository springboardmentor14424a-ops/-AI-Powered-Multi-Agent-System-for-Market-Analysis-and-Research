from __future__ import annotations
from typing import Any, TypedDict
from datetime import datetime, timezone
import json
from langgraph.graph import StateGraph, END
from app.yahoo_data_service import get_stock_data
from app.fundamental_analysis_agent import run_fundamental_analysis
from app.technical_analysis_agent import TechnicalAnalysisAgent
from app.news_sentiment_agent import run_news_sentiment_analysis
from app.risk_analysis_agent import run_risk_analysis

MAX_RETRIES = 2
PERIOD_MAP = {"1 Month":"1mo","3 Months":"3mo","6 Months":"6mo","1 Year":"1y","5 Years":"5y"}
technical_agent = TechnicalAnalysisAgent()

class SupervisorState(TypedDict, total=False):
    request: dict
    ticker: str
    company_name: str
    market: str
    analysis_period: str
    plan: list
    progress: list
    attempts: dict
    outputs: dict
    errors: dict
    final_report: dict
    report_text: str
    status: str

def _event(task, status, detail):
    return {"task":task,"status":status,"detail":detail,"timestamp":datetime.now(timezone.utc).isoformat()}

def understand_request(state: SupervisorState) -> dict:
    req = state.get("request", {})
    ticker = str(req.get("ticker","")).strip().upper()
    period = req.get("analysis_period","1 Year")
    if not ticker:
        return {"status":"failed","errors":{"request":"Ticker is required."}}
    if period not in PERIOD_MAP:
        return {"status":"failed","errors":{"request":f"Unsupported analysis period: {period}"}}
    return {
        "ticker":ticker, "company_name":req.get("company_name") or ticker,
        "market":str(req.get("market") or "Unknown").upper(), "analysis_period":period,
        "status":"running",
        "plan":["Retrieve historical market data","Run Fundamental Analysis Agent",
                "Run Technical Analysis Agent","Run News and Sentiment Agent",
                "Run Risk Analysis Agent","Validate structured outputs and compile report"],
        "progress":[_event("Supervisor","completed","Research request understood; execution plan created.")],
        "attempts":{}, "outputs":{}, "errors":{}
    }

def _retry(state, name, operation):
    attempts=dict(state.get("attempts",{})); errors=dict(state.get("errors",{}))
    progress=list(state.get("progress",[])); value=None; last_error=None
    for attempt in range(1, MAX_RETRIES+1):
        attempts[name]=attempt
        progress.append(_event(name,"running",f"Attempt {attempt} of {MAX_RETRIES}."))
        try:
            value=operation()
            if value is None or value == {} or value == []:
                raise ValueError("Agent returned an empty result.")
            progress.append(_event(name,"completed",f"Completed on attempt {attempt}."))
            errors.pop(name,None)
            return value,attempts,errors,progress
        except Exception as exc:
            last_error=f"{type(exc).__name__}: {exc}"
            progress.append(_event(name,"retrying" if attempt<MAX_RETRIES else "unavailable",last_error))
    errors[name]=last_error or "Unknown error"
    return None,attempts,errors,progress

def _save_agent(state, name, operation):
    value,attempts,errors,progress=_retry(state,name,operation)
    outputs=dict(state.get("outputs",{})); outputs[name]=value
    return {"outputs":outputs,"attempts":attempts,"errors":errors,"progress":progress}

def retrieve_historical(state):
    return _save_agent(state,"historical_data",lambda:get_stock_data(state["ticker"],state["analysis_period"]))

def run_fundamental(state):
    return _save_agent(state,"fundamental_analysis",lambda:run_fundamental_analysis(state["ticker"]))

def run_technical(state):
    return _save_agent(state,"technical_analysis",lambda:technical_agent.analyze_stock(
        state["ticker"],period=PERIOD_MAP[state["analysis_period"]],interval="1d"))

def run_news(state):
    value,attempts,errors,progress=_retry(state,"news_analysis",lambda:run_news_sentiment_analysis(
        state["ticker"],limit=20,include_official_filings=True))
    if isinstance(value,dict) and value.get("status")=="no_data":
        errors=dict(errors); errors["news_analysis"]=value.get("analysis_summary","News feed returned no items.")
        progress.append(_event("news_analysis","unavailable","No news or filings returned; no news findings will be invented."))
    outputs=dict(state.get("outputs",{})); outputs["news_analysis"]=value
    return {"outputs":outputs,"attempts":attempts,"errors":errors,"progress":progress}

def run_risk(state):
    out=state.get("outputs",{})
    fundamental=out.get("fundamental_analysis") or {}
    sector=str(fundamental.get("company",{}).get("sector") or "").lower()
    risks=[]
    if "technology" in sector:
        risks=["Technology competition","Cybersecurity and privacy exposure","Regulatory scrutiny"]
    elif "consumer" in sector or "retail" in sector:
        risks=["Consumer-demand sensitivity","Competitive pricing and margin pressure","Supply-chain exposure"]
    return _save_agent(state,"risk_analysis",lambda:run_risk_analysis(
        ticker=state["ticker"],historical_data=out.get("historical_data"),
        fundamental_analysis=out.get("fundamental_analysis"),
        technical_analysis=out.get("technical_analysis"),
        news_analysis=out.get("news_analysis"),sector_risks=risks))

def render_report_text(report):
    lines=[report["title"],"="*72,f"Ticker: {report['ticker']}",
        f"Company: {report.get('company_name')}",f"Market: {report.get('market')}",
        f"Period: {report.get('analysis_period')}",f"Generated: {report.get('generated_at')}",
        f"Status: {report.get('status')}","","EXECUTION PLAN","-"*72]
    lines += [f"{i}. {x}" for i,x in enumerate(report.get("execution_plan",[]),1)]
    lines += ["","VALIDATION","-"*72]
    for name,item in report.get("validation",{}).items(): lines.append(f"{name}: {item['status']}")
    lines += ["","AGENT OUTPUTS","-"*72]
    for name,value in report.get("agent_outputs",{}).items():
        lines += ["",name.upper(), "UNAVAILABLE after configured retries." if value is None else json.dumps(value,indent=2,ensure_ascii=False,default=str)]
    lines += ["","AGENT ERRORS / DATA GAPS","-"*72]
    lines += [f"- {k}: {v}" for k,v in report.get("agent_errors",{}).items()] or ["No agent failures recorded."]
    lines += ["","CONCLUSION",report["conclusion"],"",report["disclaimer"]]
    return "\n".join(lines)

def validate_and_compile(state):
    outputs=dict(state.get("outputs",{})); errors=dict(state.get("errors",{}))
    required=["historical_data","fundamental_analysis","technical_analysis","news_analysis","risk_analysis"]
    validation={}
    for key in required:
        valid=isinstance(outputs.get(key),dict) and bool(outputs.get(key))
        validation[key]={"valid":valid,"status":"available" if valid else "unavailable"}
        if not valid: errors.setdefault(key,"No validated structured output returned.")
    progress=list(state.get("progress",[]))
    progress.append(_event("Supervisor validation","completed","Structured results checked; gaps remain explicitly unavailable."))
    report={
        "title":f"Multi-Agent Research Report - {state['ticker']}",
        "ticker":state["ticker"],"company_name":state.get("company_name"),
        "market":state.get("market"),"analysis_period":state.get("analysis_period"),
        "generated_at":datetime.now(timezone.utc).isoformat(),
        "status":"completed_with_gaps" if errors else "completed",
        "execution_plan":state.get("plan",[]),"progress":progress,
        "attempts":state.get("attempts",{}),"validation":validation,
        "agent_errors":errors,"agent_outputs":outputs,
        "conclusion":"This report contains validated results returned by the available agents. Failed or unavailable outputs are identified; no missing data or news has been fabricated.",
        "disclaimer":"Automated research support only. Not investment advice or a stock-price prediction."
    }
    return {"final_report":report,"report_text":render_report_text(report),"progress":progress,"errors":errors,"status":report["status"]}

def build_supervisor_graph():
    g=StateGraph(SupervisorState)
    for name,fn in [("understand",understand_request),("historical",retrieve_historical),
        ("fundamental",run_fundamental),("technical",run_technical),("news",run_news),
        ("risk",run_risk),("validate",validate_and_compile)]:
        g.add_node(name,fn)
    g.set_entry_point("understand")
    def valid_request(s): return "historical" if s.get("ticker") and s.get("status")!="failed" else END
    g.add_conditional_edges("understand",valid_request,{"historical":"historical",END:END})
    g.add_edge("historical","fundamental"); g.add_edge("fundamental","technical")
    g.add_edge("technical","news"); g.add_edge("news","risk"); g.add_edge("risk","validate")
    g.add_edge("validate",END)
    return g.compile()

supervisor_graph=build_supervisor_graph()

def run_supervisor_research(request:dict)->dict:
    result=supervisor_graph.invoke({"request":request})
    if result.get("status")=="failed":
        raise ValueError(result.get("errors",{}).get("request","Invalid research request."))
    return result["final_report"]
