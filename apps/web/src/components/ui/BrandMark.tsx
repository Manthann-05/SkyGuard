import Image from "next/image";

export function BrandMark() {
  return (
    <span className="sg-card-3d-sm flex size-10 shrink-0 items-center justify-center bg-[#f6f5f0] p-0.5">
      <Image
        src="/skyguard-mark.png"
        alt=""
        aria-hidden="true"
        width={36}
        height={36}
        priority
        className="size-full object-contain"
      />
    </span>
  );
}
