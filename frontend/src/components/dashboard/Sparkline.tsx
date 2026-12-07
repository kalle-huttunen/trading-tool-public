import { Area, AreaChart, ResponsiveContainer, YAxis } from "recharts";
import { CHART_COLORS } from "../../lib/chartTheme";

interface SparklineProps {
  values: number[];
  height?: number;
}

export function Sparkline({ values, height = 36 }: SparklineProps) {
  if (values.length < 2) {
    return (
      <div style={{ height }} className="text-text-faint text-xs">
        —
      </div>
    );
  }
  const data = values.map((v, i) => ({ i, v }));
  const trendUp = values[values.length - 1]! >= values[0]!;
  const color = trendUp ? CHART_COLORS.positive : CHART_COLORS.negative;
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 2, right: 0, bottom: 2, left: 0 }}>
          <YAxis hide domain={["dataMin", "dataMax"]} />
          <Area
            type="monotone"
            dataKey="v"
            stroke={color}
            fill={color}
            fillOpacity={0.15}
            strokeWidth={1.5}
            isAnimationActive={false}
            dot={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
