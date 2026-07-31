/** Whether the simulation engine UI/API should be available in this build. */
export function isSimulationEnabled(): boolean {
  const flag = process.env.NEXT_PUBLIC_SIMULATION_ENABLED;
  if (flag === "true") return true;
  if (flag === "false") return false;
  return process.env.NODE_ENV !== "production";
}
