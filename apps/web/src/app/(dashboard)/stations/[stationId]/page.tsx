import { StationDetail } from "@/components/stations/StationDetail";

export default async function StationPage({ params }: { params: Promise<{ stationId: string }> }) {
  const { stationId } = await params;
  return <StationDetail stationId={stationId} />;
}
