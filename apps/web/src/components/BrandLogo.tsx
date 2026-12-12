import kigLogo from "../favicon.svg";

type BrandLogoProps = { className?: string; size?: number };

export default function BrandLogo({ className, size = 32 }: BrandLogoProps) {
  return <img className={className} src={kigLogo} width={size} height={size} alt="" aria-hidden="true" />;
}
