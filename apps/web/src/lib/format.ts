export function formatIst(value: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Kolkata",
  }).format(new Date(value));
}

export function formatParameter(parameter: string): string {
  const names: Record<string, string> = {
    t_c: "Temperature",
    p_hpa: "Pressure",
    rh_pct: "Relative humidity",
  };
  return names[parameter] ?? parameter;
}

export function parameterUnit(parameter: string): string {
  const units: Record<string, string> = {
    t_c: "°C",
    p_hpa: "hPa",
    rh_pct: "%",
  };
  return units[parameter] ?? "";
}
