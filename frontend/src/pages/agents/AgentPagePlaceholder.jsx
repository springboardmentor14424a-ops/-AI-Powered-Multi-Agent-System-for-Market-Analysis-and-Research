import { useResearch } from "../../context/ResearchContext";

export default function AgentPagePlaceholder({ title }) {
  const { selectedTicker, selectedMarket, activeTaskId } = useResearch();

  return (
    <div className="space-y-4">
      <h1 className="font-display text-2xl font-semibold text-[#F5D793]">{title}</h1>
      <div className="p-4 rounded-2xl bg-[#0E1029] border border-[#1E224A] text-sm">
        Company: <span className="text-[#E6C27A] font-semibold">{selectedTicker}</span> ({selectedMarket})
        {activeTaskId && <span className="ml-3 text-[#E0E1EE]/60">Task #{activeTaskId}</span>}
      </div>
    </div>
  );
}