import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import api from "../api/client";

const ResearchContext = createContext(null);

export function ResearchProvider({ children }) {
  const [searchParams, setSearchParams] = useSearchParams();

  const [activeTaskId, setActiveTaskId] = useState(() => searchParams.get("taskId") || "");
  const [selectedTicker, setSelectedTicker] = useState("RELIANCE");
  const [selectedMarket, setSelectedMarket] = useState("NSE");
  const [selectedPeriod, setSelectedPeriod] = useState("6mo");
  const [activeReport, setActiveReport] = useState(null);
  const [tasksHistory, setTasksHistory] = useState([]);
  const [loadingTask, setLoadingTask] = useState(false);

  const loadTasksHistory = useCallback(async () => {
    try {
      const res = await api.get("/research/tasks");
      const items = Array.isArray(res.data) ? res.data : res.data?.tasks || [];
      setTasksHistory(items);
      return items;
    } catch {
      return [];
    }
  }, []);

  const selectTask = useCallback(
    async (taskId, fallbackReport = null) => {
      if (!taskId) return;
      const idStr = String(taskId);
      setActiveTaskId(idStr);

      const nextParams = new URLSearchParams(searchParams);
      nextParams.set("taskId", idStr);
      setSearchParams(nextParams, { replace: true });

      if (fallbackReport) {
        setActiveReport(fallbackReport);
        const rep = fallbackReport.report || fallbackReport;
        if (rep.symbol) setSelectedTicker(rep.symbol);
        if (rep.market) setSelectedMarket(rep.market);
        if (rep.analysis_period) setSelectedPeriod(rep.analysis_period);
        return;
      }

      setLoadingTask(true);
      try {
        const res = await api.get(`/research/tasks/${idStr}`);
        const payload = res.data?.report ? res.data : { report: res.data };
        setActiveReport(payload);
        const rep = payload.report || payload;
        if (rep.symbol || rep.ticker) setSelectedTicker(rep.symbol || rep.ticker);
        if (rep.market) setSelectedMarket(rep.market);
        if (rep.analysis_period || rep.period) setSelectedPeriod(rep.analysis_period || rep.period);
      } catch (err) {
        console.error("Failed to load research task:", err);
      } finally {
        setLoadingTask(false);
      }
    },
    [searchParams, setSearchParams]
  );

  useEffect(() => {
    loadTasksHistory();
  }, [loadTasksHistory]);

  useEffect(() => {
    const urlTaskId = searchParams.get("taskId");
    if (urlTaskId && urlTaskId !== activeTaskId) {
      selectTask(urlTaskId);
    }
  }, [searchParams, activeTaskId, selectTask]);

  return (
    <ResearchContext.Provider
      value={{
        activeTaskId,
        selectedTicker,
        setSelectedTicker,
        selectedMarket,
        setSelectedMarket,
        selectedPeriod,
        setSelectedPeriod,
        activeReport,
        setActiveReport,
        tasksHistory,
        loadTasksHistory,
        selectTask,
        loadingTask,
      }}
    >
      {children}
    </ResearchContext.Provider>
  );
}

export function useResearch() {
  const ctx = useContext(ResearchContext);
  if (!ctx) throw new Error("useResearch must be used inside <ResearchProvider>");
  return ctx;
}