import * as React from 'react'

export interface BrandMarkProps extends React.SVGProps<SVGSVGElement> {
  size?: number | string
}

export function BrandMark({
  size,
  className,
  style,
  ...rest
}: BrandMarkProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      style={size != null ? { width: size, height: size, ...style } : style}
      {...rest}
    >
      <path d="M3 12 L7 12 L9.5 6 L13 18 L15.5 12 L21 12" />
    </svg>
  )
}
