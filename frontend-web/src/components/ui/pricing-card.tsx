import React from "react";
import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { Check } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription, CardFooter } from "./card";
import { Button } from "./button";
import { cn } from "@/lib/utils";

export interface PricingPlan {
  title: string;
  price: {
    monthly: number;
    yearly: number;
  };
  description: string;
  features: string[];
  buttonText: string;
  buttonVariant: "default" | "outline" | "gradient";
  highlighted?: boolean;
}

interface PricingCardProps {
  plan: PricingPlan;
  yearly: boolean;
  index: number;
}

export function PricingCard({ plan, yearly, index }: PricingCardProps) {
  const navigate = useNavigate();
  
  const handleClick = () => {
    if (plan.buttonText === "开始使用") {
      navigate("/auth/register");
    } else if (plan.buttonText === "联系我们") {
      navigate("/contact");
    } else {
      navigate(
        `/payment?plan=${plan.title === "专业版" ? "pro" : "enterprise"}&cycle=${yearly ? "yearly" : "monthly"}`
      );
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: index * 0.1 }}
      className={cn(
        "h-full",
        plan.highlighted && "md:scale-105 z-10"
      )}
    >
      <Card className={cn(
        "h-full border-gray-800 bg-gray-900/50 backdrop-blur-sm transition-all duration-300 hover:bg-gray-900/70 hover:translate-y-[-4px]",
        plan.highlighted && "border-indigo-600/50 shadow-lg shadow-indigo-900/20"
      )}>
        <CardHeader className={cn(
          "border-b border-gray-800 pb-6",
          plan.highlighted && "bg-indigo-900/10"
        )}>
          <CardTitle className="text-2xl font-bold text-white text-center">
            {plan.title}
          </CardTitle>
          <CardDescription className="text-gray-400 text-center">
            {plan.description}
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-6">
          <div className="flex justify-center items-baseline mb-6">
            <span className="text-4xl font-bold text-white">¥{yearly ? plan.price.yearly : plan.price.monthly}</span>
            <span className="text-gray-400 ml-2">/月</span>
          </div>
          
          <ul className="space-y-3 mb-6">
            {plan.features.map((feature) => (
              <li key={feature} className="flex items-start">
                <Check className="h-5 w-5 text-indigo-500 mr-2 mt-0.5 flex-shrink-0" />
                <span className="text-gray-300 text-sm">{feature}</span>
              </li>
            ))}
          </ul>
        </CardContent>
        <CardFooter>
          <Button 
            onClick={handleClick}
            variant={plan.buttonVariant === "gradient" ? "gradient" : plan.buttonVariant === "outline" ? "outline" : "default"}
            className={cn(
              "w-full rounded-full", 
              plan.buttonVariant === "outline" && "border-gray-700 text-white hover:bg-gray-800 hover:text-white"
            )}
          >
            {plan.buttonText}
          </Button>
        </CardFooter>
      </Card>
    </motion.div>
  );
}