import { Bar, BarChart, CartesianGrid, Legend, Tooltip, XAxis, YAxis } from "recharts";

import type { Evaluation } from "../api";
import { CONTESTANTS } from "../evaluations";
import { countByBand } from "../rooms";

const INK = { fill: "var(--quiet)", fontSize: 12 };

/** How the room captured is spread over the deals, for one evaluation or two side by side. */
export function RoomChart({ evaluations }: { evaluations: Evaluation[] }) {
  return (
    <div className="chart">
      <BarChart
        responsive
        data={countByBand(evaluations)}
        barGap={2}
        margin={{ top: 8, right: 8, bottom: 16, left: 0 }}
        style={{ width: "100%", height: "100%" }}
      >
        <CartesianGrid vertical={false} stroke="var(--row)" />
        <XAxis
          dataKey="band"
          tick={INK}
          tickLine={false}
          stroke="var(--row)"
          label={{ value: "Share of the room won", position: "insideBottom", offset: -10, ...INK }}
        />
        <YAxis
          allowDecimals={false}
          tick={INK}
          tickLine={false}
          axisLine={false}
          width={44}
          label={{ value: "Deals", angle: -90, position: "insideLeft", ...INK }}
        />
        <Tooltip
          cursor={{ fill: "var(--row)" }}
          contentStyle={{ background: "var(--panel)", border: 0, borderRadius: 6 }}
          itemStyle={{ color: "var(--ink)" }}
        />
        {evaluations.length > 1 && (
          <Legend position="top" formatter={(name) => <span className="quiet">{name}</span>} />
        )}
        {evaluations.map(({ contestant }) => (
          <Bar
            key={contestant}
            dataKey={contestant}
            name={CONTESTANTS[contestant]}
            fill={`var(--${contestant})`}
            maxBarSize={24}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
        ))}
      </BarChart>
    </div>
  );
}
