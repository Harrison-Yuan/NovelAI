import React from 'react';
import { 
  ExclamationCircleIcon, 
  InformationCircleIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon
} from '@heroicons/react/24/outline';

interface StepInfoCardProps {
  title: string;
  description: string;
  type?: 'info' | 'warning' | 'success' | 'error';
  className?: string;
}

const StepInfoCard: React.FC<StepInfoCardProps> = ({
  title,
  description,
  type = 'info',
  className = ''
}) => {
  const getIconAndColors = () => {
    switch (type) {
      case 'warning':
        return {
          icon: ExclamationTriangleIcon,
          bgColor: 'bg-yellow-50',
          borderColor: 'border-yellow-100',
          iconColor: 'text-yellow-500',
          titleColor: 'text-yellow-900',
          descColor: 'text-yellow-700'
        };
      case 'success':
        return {
          icon: CheckCircleIcon,
          bgColor: 'bg-green-50',
          borderColor: 'border-green-100',
          iconColor: 'text-green-500',
          titleColor: 'text-green-900',
          descColor: 'text-green-700'
        };
      case 'error':
        return {
          icon: ExclamationCircleIcon,
          bgColor: 'bg-red-50',
          borderColor: 'border-red-100',
          iconColor: 'text-red-500',
          titleColor: 'text-red-900',
          descColor: 'text-red-700'
        };
      default: // info
        return {
          icon: InformationCircleIcon,
          bgColor: 'bg-blue-50',
          borderColor: 'border-blue-100',
          iconColor: 'text-blue-500',
          titleColor: 'text-blue-900',
          descColor: 'text-blue-700'
        };
    }
  };

  const { 
    icon: Icon, 
    bgColor, 
    borderColor, 
    iconColor, 
    titleColor, 
    descColor 
  } = getIconAndColors();

  return (
    <div className={`${bgColor} rounded-lg p-4 border ${borderColor} ${className}`}>
      <div className="flex items-start space-x-3">
        <Icon className={`w-5 h-5 ${iconColor} mt-0.5 flex-shrink-0`} />
        <div>
          <h3 className={`text-sm font-medium ${titleColor}`}>{title}</h3>
          <p className={`text-sm ${descColor} mt-1`}>
            {description}
          </p>
        </div>
      </div>
    </div>
  );
};

export default StepInfoCard; 