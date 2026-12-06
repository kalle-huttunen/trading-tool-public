import { useState } from "react";
import { useParams } from "react-router-dom";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { Tabs } from "../components/Tabs";
import { HaltButton } from "../components/strategies/HaltButton";
import { ConfigTab } from "../components/strategies/tabs/ConfigTab";
import { PerformanceTab } from "../components/strategies/tabs/PerformanceTab";
import { PositionsTab } from "../components/strategies/tabs/PositionsTab";
import { ActivityTab } from "../components/strategies/tabs/ActivityTab";
import { CriteriaTab } from "../components/strategies/tabs/CriteriaTab";
import { QuarantinesTable } from "../components/strategies/QuarantinesTable";
import { useStrategyDetail } from "../api/hooks/useStrategyDetail";
import { useStrategyQuarantines } from "../api/hooks/useQuarantines";

type TabId =
  | "performance"
  | "positions"
  | "activity"
  | "criteria"
  | "config"
  | "quarantines";

function statusVariant(status: "enabled" | "halted" | "draft") {
  if (status === "halted") return "error" as const;
  if (status === "draft") return "warn" as const;
  return "neutral" as const;
}

export default function StrategyDetail() {
  const { name } = useParams<{ name: string }>();
  const [active, setActive] = useState<TabId>("performance");
  const { data, isLoading, isError, error } = useStrategyDetail(name ?? "");
  const { data: quarantinesData } = useStrategyQuarantines(name ?? "");

  if (!name) return <p className="text-text-muted text-sm">No strategy name.</p>;
  if (isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Strategy: {name}</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Strategy: {name}</h1>
        <Card title="Not found">
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }

  const tabs = [
    {
      id: "performance",
      label: "Performance",
      content: <PerformanceTab name={data.name} />,
    },
    {
      id: "positions",
      label: "Positions",
      content: <PositionsTab name={data.name} />,
    },
    {
      id: "activity",
      label: "Activity",
      content: <ActivityTab name={data.name} />,
    },
    {
      id: "criteria",
      label: "Criteria",
      content: <CriteriaTab name={data.name} />,
    },
    {
      id: "config",
      label: "Config",
      content: (
        <ConfigTab config={data.config} criteria={data.promotion_criteria} />
      ),
    },
    {
      id: "quarantines",
      label: "Quarantines",
      content: (
        <QuarantinesTable items={quarantinesData?.items ?? []} />
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-semibold text-text">{data.name}</h1>
          <Badge variant={data.mode === "live" ? "ok" : "neutral"}>
            {data.mode}
          </Badge>
          <Badge variant={statusVariant(data.status)}>{data.status}</Badge>
          <span className="text-text-faint text-sm">
            {data.markets.join(", ")}
          </span>
        </div>
        <HaltButton strategyName={data.name} isHalted={data.status === "halted"} />
      </div>
      <Tabs
        tabs={tabs}
        activeId={active}
        onChange={(id) => setActive(id as TabId)}
      />
    </div>
  );
}
