import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { PricingCard, type PricingPlan } from "@/components/ui/pricing-card";
import { fadeUp, VIEWPORT_ONCE } from "@/lib/motion";
import { getPlanPrices } from "@/api/payment";
import { Check } from "lucide-react";

/**
 * 页面上的**文案**（标题、说明、按钮）住在这里；**价格不住在这里**（v4.2）：
 * 以前这里硬编码了一份 49/39、199/159，付款页又硬编码了 49/468、199/1908，
 * 后端 `PLAN_PRICES` 是第三份 39.99/399.99 ⇒ 三个产地，而最终收多少钱由 URL 上的 `?amount=` 说了算。
 * 现在金额只有一个产地：`GET /payment/plans`。取不到价格就宁可空着，不"先写一个数"。
 *
 * 🔴 v4.7 撤掉了这里卖的**能力**。原先每张卡片列着"每月5000字AI写作额度""知识图谱"
 * "自定义类型与文风""AI 一致性检查"，下面是四条 FAQ（随时升降级、可购买额外额度、
 * 在账单页面申请发票）——实测结果（逐项读码，不是推测）：
 * · 字数额度/配额闸门：全后端**零判定点**，5000/50000/200000 这三个数字在代码里不存在；
 * · 档位与功能绑定：没有 `has_feature`/`require_plan` 这类东西，`get_active_subscription` 零调用方
 *   ⇒ 付费不解锁任何能力；
 * · 发票入口 / 账单页 / 升降级通路：路由表里没有 `billing`、没有 `subscription`，后端无对应端点；
 * · 场景管理、自定义类型与文风（只有零消费者的字段与 Schema）、AI 一致性检查：无实现产地。
 * ⇒ 那些不是"卖点写得激进"，是**对外谎**，而且与刚写下的服务条款第 6 节直接互相打脸
 *   （条款承认"档位还不与任何功能限制绑定"）。
 * ⇒ 现在这里只列**全站已实现的能力**（不按档分配，因为今天什么都不按档分配），
 *   每一项都能在代码里指出产地——封条是 `test_every_pricing_capability_has_a_code_origin`，
 *   写不出产地的那一项就不要往这里加。
 * ⇒ **支付引导一并撤掉**（同一刀的后半）：两张付费卡的按钮原本直连 `/payment` 下单，
 *   而下单改变的只有账单——收钱买一个今天兑现不了的差异是不可逆损失。按钮换成一句状态
 *   （`pricing-card.tsx::UPGRADE_UNAVAILABLE`），`action: "pay"` 整条删掉。
 *   `/payment`、`/payment/callback` 路由与后端支付通路**保留**：将来判定点做出来，
 *   接回来的是那个按钮，不是这句话。
 */
interface PlanCopy {
  id: string;
  title: string;
  description: string;
  /**
   * 这一档**今天实际给到什么**——不是卖点清单。
   * v4.7 撤掉了原先的 `features`：那些条目（每月 N 字额度、无限角色、知识图谱、
   * 自定义类型与文风、AI 一致性检查）在后端找不到任何判定点或实现产地，
   * 而按档位列本身就假设"档位会解锁不同的东西"——那件事不存在（服务条款第 6 节承认了）。
   */
  status: string;
  /** 只有 `action === "register"` 会用上这句（付费两档展示的是状态，不是按钮）。 */
  buttonText?: string;
  /** 与 `PricingPlan.action` 同一套取值；v4.7 撤掉了 `"pay"`。 */
  action: "register" | "unavailable";
  buttonVariant: "default" | "outline" | "gradient";
  highlighted?: boolean;
}

/**
 * 全站已实现的能力。⚠️ **不按档分配**：后端没有任何"按套餐解锁功能"的判定点
 * （没有 `has_feature`/`require_plan` 一类东西，`get_active_subscription` 零调用方），
 * 所以今天三档用的是同一套能力。等卖点定真（L1-1）+ 额度闸门做出来（L0-6）之后，
 * 这份清单才可以按档拆——而拆的前提是先有那个判定点，不是先写文案。
 *
 * 每一项都必须能在代码里指出产地，产地表住在
 * `backend/tests/test_release_gate.py::PRICING_CAPABILITIES`，判据三个方向都钉：
 * 这里多写一项（表里认领不上、代码里找不到产地）红，表里有而这里不列了红，
 * 代码里那个产地被删/改名而这里还列着也红。
 */
const IMPLEMENTED_CAPABILITIES = [
  "本地作品存储：正文与历史版本都在你自己电脑上",
  "角色与设定管理",
  "伏笔与冲突追踪",
  "世界观与力量体系",
  "章节版本历史与回退",
  "人物关系与势力管理",
  "快速起名",
  "结构与节奏分析",
  "文风基线测量",
  "大纲管理与模板导入",
  "AI 写作助手（案头）",
];

const planCopy: PlanCopy[] = [
  {
    id: "free",
    title: "免费版",
    description: "适合个人尝试和轻度使用",
    status: "包含下面全部已实现能力（所有账号同一套）",
    buttonText: "免费注册账号",
    action: "register",
    buttonVariant: "outline",
  },
  {
    id: "pro",
    title: "专业版",
    description: "适合长期写作的个人作者",
    status: "与免费版同一套能力，付费不额外解锁功能",
    // v4.7 撤掉支付引导：这一档原先的按钮直连 `/payment` 下单，而实测付费不解锁任何东西
    // （没有按套餐解锁的判定点、没有额度闸门）——收钱买一个今天不存在的差异，
    // 是不可逆损失加静默错误。要做成真的是先写那个判定点（L0-6），不是先摆按钮。
    action: "unavailable",
    buttonVariant: "gradient",
    highlighted: true,
  },
  {
    id: "enterprise",
    title: "企业版",
    description: "适合工作室与出版机构",
    status: "与免费版同一套能力；批量席位与协作还没做",
    // 这一档原先的按钮经历"联系我们→/contact 断链→下单"三次改口；现在三档统一：
    // 没有真通路就只说状态。要做销售洽谈，得先有一个真的受理渠道（邮箱/表单）。
    action: "unavailable",
    buttonVariant: "outline",
  },
];

// 背景渐变容器
const GradientContainer = ({ className }: { className?: string }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.5 }}
    className={cn(
      "absolute inset-0 pointer-events-none overflow-hidden",
      className,
    )}
  >
    <div className="absolute inset-x-0 top-0 h-[60vh] bg-grid-dots mask-fade-radial" />
    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[800px] rounded-full bg-gradient-radial from-brand-500/20 to-transparent opacity-40" />
    <div className="absolute bottom-0 right-0 w-[600px] h-[600px] rounded-full bg-gradient-radial from-brand-purple/10 to-transparent opacity-20" />
  </motion.div>
);

export default function PricingPage() {
  const [yearly, setYearly] = useState(false);
  const [prices, setPrices] = useState<Record<
    string,
    Record<string, number>
  > | null>(null);

  useEffect(() => {
    let alive = true;
    getPlanPrices()
      .then((res) => {
        if (alive) setPrices(res.prices);
      })
      .catch(() => {
        // 取不到价格就保持 null：卡片会显式说"价格暂时取不到"，而不是显示一个猜的数。
        if (alive) setPrices(null);
      });
    return () => {
      alive = false;
    };
  }, []);

  const plans: PricingPlan[] = planCopy.map((copy) => ({
    ...copy,
    price: prices?.[copy.id] ?? null,
  }));

  // 年付"省 X%"是从服务端那两个数**算出来的**，不是页面上写死的一句承诺
  //（原先硬写"省20%"，而真实档位是 39.99 / 399.99 ⇒ 约 16.7%，那句话没有任何产地）。
  const proPrice = prices?.pro;
  const yearlySaving =
    proPrice && proPrice.monthly > 0
      ? Math.round((1 - proPrice.yearly / (proPrice.monthly * 12)) * 100)
      : null;

  return (
    <div className="relative min-h-screen w-full text-ink-primary pb-20">
      {/* 背景渐变 */}
      <GradientContainer />

      {/* 头部区域 */}
      <section className="relative pt-32 md:pt-44 pb-20 md:pb-32 px-6">
        <motion.div
          initial="hidden"
          animate="visible"
          className="max-w-4xl mx-auto text-center"
        >
          <motion.h1
            variants={fadeUp}
            custom={0}
            className="text-5xl md:text-7xl lg:text-display font-semibold tracking-tight leading-[1.05] bg-brand-gradient bg-clip-text text-transparent"
          >
            选择适合您的方案
          </motion.h1>
          <motion.p
            variants={fadeUp}
            custom={1}
            className="mt-8 text-lg md:text-2xl text-ink-secondary leading-relaxed max-w-2xl mx-auto"
          >
            三档定价，今天给到的是同一套能力，因此暂不开放升级。
            把「哪一档给什么」写在卡片上会是不实陈述——后端还没有「按套餐解锁功能」这件事。
          </motion.p>

          {/* 计费方式切换 */}
          <motion.div
            variants={fadeUp}
            custom={2}
            className="mt-12 flex items-center justify-center gap-4"
          >
            <span
              className={cn(
                "text-sm font-medium transition-colors",
                yearly ? "text-ink-tertiary" : "text-ink-primary",
              )}
            >
              月付
            </span>
            <Switch checked={yearly} onCheckedChange={setYearly} />
            <div className="flex items-center gap-2">
              <span
                className={cn(
                  "text-sm font-medium transition-colors",
                  yearly ? "text-ink-primary" : "text-ink-tertiary",
                )}
              >
                年付
              </span>
              {yearlySaving !== null && yearlySaving > 0 && (
                <span className="text-xs px-2.5 py-1 rounded-full bg-brand-gradient text-white font-medium">
                  省{yearlySaving}%
                </span>
              )}
            </div>
          </motion.div>
        </motion.div>
      </section>

      {/* 定价卡片区域 */}
      <section className="relative px-6 pb-24 md:pb-32">
        <div className="max-w-6xl mx-auto">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-6">
            {plans.map((plan, index) => (
              <PricingCard
                key={plan.title}
                plan={plan}
                yearly={yearly}
                index={index}
              />
            ))}
          </div>
        </div>
      </section>

      {/* 已实现能力（全站一份，不按档分配） */}
      <section className="relative px-6 pb-20 md:pb-28">
        <div className="max-w-5xl mx-auto pt-12 border-t border-line-1">
          <motion.div
            initial="hidden"
            whileInView="visible"
            viewport={VIEWPORT_ONCE}
            className="mb-12"
          >
            <motion.h2
              variants={fadeUp}
              custom={0}
              className="text-section font-semibold tracking-tight bg-brand-gradient bg-clip-text text-transparent"
            >
              今天已经实现的能力
            </motion.h2>
            <motion.p
              variants={fadeUp}
              custom={1}
              className="mt-4 text-sm md:text-base text-ink-secondary leading-relaxed max-w-3xl"
            >
              下面这一份是所有账号共用的清单。它不按档分配，因为后端还没有
              「按套餐解锁功能」这件事——一份按档位拆开的能力表，会是在卖不存在的东西。
            </motion.p>
          </motion.div>

          <ul className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-3">
            {IMPLEMENTED_CAPABILITIES.map((capability, index) => (
              <motion.li
                key={capability}
                initial="hidden"
                whileInView="visible"
                viewport={VIEWPORT_ONCE}
                variants={fadeUp}
                custom={index}
                className="flex items-start"
              >
                <Check className="h-5 w-5 text-brand-400 mr-2 mt-0.5 flex-shrink-0" />
                <span className="text-ink-secondary text-sm">{capability}</span>
              </motion.li>
            ))}
          </ul>

          {/*
            原先这里是四条「常见问题」：随时升降级、超额可购买额外额度、在账单页面申请发票。
            实测：升降级没有任何通路（路由表里没有 billing/subscription，后端没有变更端点）、
            字数额度连闸门都不存在（L0-6）、发票入口不存在（服务条款第 6 节自己承认了）。
            ⇒ 撤掉整块，不逐条改措辞：一段以「答疑」为形式的功能介绍，
               每条都在替不存在的东西背书。要讲的规定都在服务条款里，那里只有一个产地。
          */}
          <div className="mt-14 pt-8 border-t border-line-1">
            <p className="text-sm text-ink-secondary leading-relaxed max-w-3xl">
              付费档位与功能/用量的绑定还没实现，所以这一页当前不开放升级：没有判定点之前收钱，
              收到的是一个今天兑现不了的差异。计费周期、退款、发票这些当前版本实际能做到什么，写在
              <Link to="/terms" className="text-ink-primary underline mx-1">
                服务条款第 6 节与第 8 节
              </Link>
              ——那些话只在那里写一次，这里不再复述一遍（两处散文迟早漂开，而漂开的那一处照样对外生效）。
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
