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
      <SheetContent side="left" className="w-[300px] sm:w-[350px] bg-gray-900 text-white border-r border-gray-800">
        <SheetHeader>
          <SheetTitle className="text-white">{title}</SheetTitle>
          {description && (
            <SheetDescription className="text-gray-400">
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
                  ? "justify-start bg-indigo-600 hover:bg-indigo-700 text-white"
                  : "justify-start text-gray-300 hover:text-white hover:bg-gray-800"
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