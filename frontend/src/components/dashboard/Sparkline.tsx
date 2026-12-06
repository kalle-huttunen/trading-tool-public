import { Area, AreaChart, ResponsiveContainer, YAxis } from "recharts";

interface SparklineProps {
  values: number[];
  height?: number;
}

export function Sparkline({ values, height = 36 }: SparklineProps) {
  if (values.length < 2) {
    return <div style={{ height }} className="text-text-faint text-xs">—</div>;
  }
  const data = values.map((v, i) => ({ i, v }));
  const trendUp = values[values.length - 1]! >= values[0]!;
  const color = trendUp ? "rgb(52 211 153)" : "rgb(248 113 113)";
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 0, right: 0, bottom: 0, left: 0 }}>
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
