import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

function fmtDate(s) {
  return new Date(s).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export default function PainTrendChart({ checkins }) {
  const data = checkins.map((c) => ({
    date: fmtDate(c.created_at),
    pain: c.symptoms?.pain_level ?? 0,
  }));

  return (
    <div className="card">
      <h3>Pain level trend</h3>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
          <XAxis dataKey="date" tick={{ fontSize: 12 }} stroke="var(--muted)" />
          <YAxis domain={[0, 10]} tick={{ fontSize: 12 }} stroke="var(--muted)" allowDecimals={false} />
          <Tooltip
            formatter={(value) => [`${value}/10`, "Pain"]}
            contentStyle={{ borderRadius: 8, border: "1px solid var(--border)", fontSize: 13 }}
          />
          <Line
            type="monotone"
            dataKey="pain"
            stroke="var(--brand)"
            strokeWidth={2}
            dot={{ r: 4 }}
            activeDot={{ r: 6 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
