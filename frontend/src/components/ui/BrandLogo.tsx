import { BRAND } from "@/config/brand";
import { cn } from "@/lib/utils";

interface BrandLogoProps {
  className?: string;
  alt?: string;
}

/**
 * Product brand emblem, sourced from `BRAND` in `@/config/brand`.
 */
export function BrandLogo({ className, alt = BRAND.name }: BrandLogoProps) {
  return (
    <img
      src={BRAND.logoSrc}
      alt={alt}
      draggable={false}
      className={cn("select-none object-contain", className)}
    />
  );
}
