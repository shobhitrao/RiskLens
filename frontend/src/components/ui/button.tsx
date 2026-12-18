import * as React from 'react'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'group inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-[13px] font-medium tracking-[-0.005em] transition-[color,background-color,border-color,box-shadow,transform,opacity] duration-150 ease-ui cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:cursor-not-allowed hover:-translate-y-[0.5px] active:translate-y-[0.5px] active:scale-[0.975] [&_svg]:transition-transform [&_svg]:duration-150 [&_svg]:ease-ui',
  {
    variants: {
      variant: {
        default: 'rl-btn-surface rl-btn-primary',
        destructive: 'rl-btn-surface rl-btn-danger',
        outline: 'rl-btn-surface rl-btn-outline',
        secondary: 'rl-btn-surface bg-secondary text-secondary-foreground border border-border hover:bg-secondary/80 hover:border-foreground/20',
        ghost: 'text-muted-foreground hover:bg-secondary hover:text-foreground disabled:opacity-45',
        success: 'rl-btn-surface rl-btn-success',
        link: 'text-foreground underline underline-offset-4 hover:text-muted-foreground hover:translate-y-0',
      },
      size: {
        default: 'h-10 sm:h-9 px-3.5',
        sm: 'h-9 sm:h-8 rounded-lg px-3 text-xs gap-1.5',
        lg: 'h-11 sm:h-10 rounded-lg px-5',
        icon: 'h-10 w-10 sm:h-8 sm:w-8 rounded-lg',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  },
)

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, ...props }, ref) => (
    <button ref={ref} className={cn(buttonVariants({ variant, size, className }))} {...props} />
  ),
)
Button.displayName = 'Button'
