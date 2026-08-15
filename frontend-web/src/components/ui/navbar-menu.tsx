import * as React from "react"
import { Button } from "@/components/ui/button"
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet"
import { Menu } from "lucide-react"

interface NavbarMenuProps {
  title: string
  description?: string
  items: {
    title: string
    href: string
    isActive?: boolean
    onClick?: () => void
  }[]
  trigger?: React.ReactNode
  className?: string
}

export function NavbarMenu({
  title,
  description,
  items,
  trigger,
  className,
}: NavbarMenuProps) {
  return (
    <Sheet>
      <SheetTrigger asChild>
        {trigger || (
          <Button variant="ghost" size="icon" className="md:hidden">
            <Menu className="h-5 w-5" />
            <span className="sr-only">Toggle menu</span>
          </Button>
        )}
      </SheetTrigger>
      <SheetContent side="left" className="w-[300px] sm:w-[350px] bg-black/80 backdrop-blur-md text-white border-r border-line-1">
        <SheetHeader>
          <SheetTitle className="text-white">{title}</SheetTitle>
          {description && (
            <SheetDescription className="text-ink-secondary">
              {description}
            </SheetDescription>
          )}
        </SheetHeader>
        <div className="flex flex-col gap-4 py-4">
          {items.map((item, i) => (
            <SheetClose asChild key={i}>
              <Button
                asChild
                variant={item.isActive ? "default" : "ghost"}
                className={item.isActive 
                  ? "justify-start bg-brand-500 hover:bg-brand-600 text-white"
                  : "justify-start text-ink-secondary hover:text-white hover:bg-surface-3"
                }
                onClick={item.onClick}
              >
                <a href={item.href}>{item.title}</a>
              </Button>
            </SheetClose>
          ))}
        </div>
      </SheetContent>
    </Sheet>
  )
}