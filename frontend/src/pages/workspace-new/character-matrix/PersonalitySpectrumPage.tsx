import { useState } from "react";
import {
  Box,
  Typography,
  Button,
  Paper,
  Grid,
  Card,
  CardContent,
  CardActions,
  IconButton,
  Tooltip,
  TextField,
  Slider,
  Divider,
  Avatar,
  Chip,
  Stack,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  List,
  ListItem,
  ListItemText,
  ListItemAvatar,
  ListItemButton,
  Tabs,
  Tab,
  CircularProgress
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import EditIcon from "@mui/icons-material/Edit";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import SaveIcon from "@mui/icons-material/Save";
import PersonIcon from "@mui/icons-material/Person";
import SyncIcon from "@mui/icons-material/Sync";
import FormatQuoteIcon from "@mui/icons-material/FormatQuote";
import PsychologyAltIcon from "@mui/icons-material/PsychologyAlt";
import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import RestoreIcon from "@mui/icons-material/Restore";

// 人格光谱维度数据
const personalityDimensions = [
  { 
    id: "extraversion", 
    name: "外向性",
    low: "内向", 
    high: "外向",
    description: "衡量一个角色是更倾向于独处还是社交活动" 
  },
  { 
    id: "emotional", 
    name: "情绪稳定性",
    low: "敏感", 
    high: "稳定",
    description: "衡量角色面对压力和负面情绪的反应方式" 
  },
  { 
    id: "openness", 
    name: "开放性",
    low: "传统", 
    high: "创新",
    description: "衡量角色对新想法和新体验的接受程度" 
  },
  { 
    id: "conscientiousness", 
    name: "尽责性",
    low: "随性", 
    high: "严谨",
    description: "衡量角色的组织能力、责任感和自律性" 
  },
  { 
    id: "agreeableness", 
    name: "亲和性",
    low: "对抗", 
    high: "合作",
    description: "衡量角色与他人合作的意愿和处事态度" 
  },
  { 
    id: "dark", 
    name: "黑暗梯度",
    low: "光明", 
    high: "黑暗",
    description: "衡量角色行为的道德倾向和灰色地带决策" 
  },
  { 
    id: "metacognition", 
    name: "元认知系数",
    low: "直觉", 
    high: "反思",
    description: "衡量角色的自我意识和对自身思维的理解程度" 
  },
  { 
    id: "ethicalflex", 
    name: "道德弹性",
    low: "原则", 
    high: "实用",
    description: "衡量角色在面对道德两难时的适应性" 
  },
  { 
    id: "traumaindex", 
    name: "原生家庭创伤",
    low: "健康", 
    high: "创伤",
    description: "衡量角色早期经历对个性形成的影响程度" 
  }
];

// 角色数据
const characters = [
  {
    id: "c1",
    name: "林天阳",
    role: "主角",
    work: "道天玄元录",
    avatar: null,
    description: "天资聪颖的修真天才，性格坚韧，有着神秘的身世。",
    personalityTraits: {
      extraversion: 65,
      emotional: 70,
      openness: 80,
      conscientiousness: 75,
      agreeableness: 60,
      dark: 30,
      metacognition: 85,
      ethicalflex: 55,
      traumaindex: 40
    },
    dialogueStyle: "语言简洁有力，常带有一些修真界的专业术语，在面对挑战时语气坚定。受到元认知系数影响，经常进行自我反思。",
    traumaFactor: 0.3,
    stressFactor: 0.5
  },
  {
    id: "c2",
    name: "慕容清",
    role: "女主角",
    work: "道天玄元录",
    avatar: null,
    description: "冰系天灵根修士，性格冷静，家族背负使命，内心渴望自由。",
    personalityTraits: {
      extraversion: 40,
      emotional: 65,
      openness: 70,
      conscientiousness: 85,
      agreeableness: 50,
      dark: 25,
      metacognition: 75,
      ethicalflex: 40,
      traumaindex: 60
    },
    dialogueStyle: "言辞优雅得体，情绪内敛，但在关键时刻会展现坚决。受到创伤指数影响，在提及家族话题时语气会变冷。",
    traumaFactor: 0.6,
    stressFactor: 0.4
  },
  {
    id: "c3",
    name: "赵无极",
    role: "反派",
    work: "道天玄元录",
    avatar: null,
    description: "野心勃勃的宗门长老，表面谦和，内心阴暗，追求超脱的力量。",
    personalityTraits: {
      extraversion: 70,
      emotional: 75,
      openness: 55,
      conscientiousness: 80,
      agreeableness: 30,
      dark: 85,
      metacognition: 60,
      ethicalflex: 80,
      traumaindex: 75
    },
    dialogueStyle: "话语中常带有双关意味，擅长伪装和欺骗，在私下场合展现狂妄。受到黑暗梯度影响，常使用操纵性语言。",
    traumaFactor: 0.7,
    stressFactor: 0.2
  }
];

// 对话生成示例
const dialogueExamples = [
  {
    character: "c1",
    name: "林天阳",
    context: "修炼突破时",
    pressure: "medium",
    dialogue: "「这道灵气壁障...终于被我打通了！玄元九阶，我终于踏入了这个境界。」他深吸一口气，感受着体内奔涌的力量，眼中闪过一丝思索，「但这真的是我该追求的道路吗？力量的本质是什么？」"
  },
  {
    character: "c1",
    name: "林天阳",
    context: "面对生死危机",
    pressure: "high",
    dialogue: "「就算只有一线生机，我也要抓住！」他咬牙忍住伤痛，眼神坚定如铁，「我的道，还没有走完。还有太多谜题需要解开...还有她，我必须活着回去！」"
  },
  {
    character: "c2",
    name: "慕容清",
    context: "谈论家族责任",
    pressure: "high",
    dialogue: "「慕容家的命运从来不是由我们自己决定的。」她的声音冷若冰霜，却又带着难以察觉的颤抖，「但如果说这是我的宿命，那我宁愿与命运为敌。」她转过身，不让任何人看见她眼中的泪光。"
  },
  {
    character: "c3",
    name: "赵无极",
    context: "计划暴露时",
    pressure: "high",
    dialogue: "「哈哈哈！被你发现了又如何？」他脸上的温和面具彻底撕裂，露出狰狞的笑容，「弱者只配成为强者的垫脚石。历代宗主不过是愚蠢的守护者，而我将成为真正的开拓者！这个世界的规则，终将被我重写！」"
  }
];

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;

  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`personality-tabpanel-${index}`}
      aria-labelledby={`personality-tab-${index}`}
      {...other}
    >
      {value === index && (
        <Box sx={{ p: 3 }}>
          {children}
        </Box>
      )}
    </div>
  );
}

export default function PersonalitySpectrumPage() {
  const [selectedCharacter, setSelectedCharacter] = useState<string>("c1");
  const [selectedWork, setSelectedWork] = useState<string>("1");
  const [tabIndex, setTabIndex] = useState(0);
  const [traumaFactor, setTraumaFactor] = useState(0.3);
  const [stressFactor, setStressFactor] = useState(0.5);
  const [generatingDialogue, setGeneratingDialogue] = useState(false);
  
  const character = characters.find(c => c.id === selectedCharacter);

  const handleTabChange = (event: React.SyntheticEvent, newValue: number) => {
    setTabIndex(newValue);
  };

  const generateDialogue = () => {
    setGeneratingDialogue(true);
    // 模拟生成对话的延迟
    setTimeout(() => {
      setGeneratingDialogue(false);
    }, 2000);
  };

  return (
    <Box>
      <Grid container spacing={3}>
        <Grid item xs={12}>
          <Typography variant="h4" component="h1" gutterBottom>
            人格光谱技术
            <Tooltip title="2025年新标准9维度人格坐标系，帮助您创建立体丰满、行为一致的角色">
              <IconButton size="small" sx={{ ml: 1 }}>
                <InfoOutlinedIcon />
              </IconButton>
            </Tooltip>
          </Typography>
          <Typography variant="body1" color="text.secondary" paragraph>
            采用九维度性格坐标系创建立体、真实且行为一致的角色，并生成符合人物特征的对话。
          </Typography>

          <Box sx={{ mb: 3 }}>
            <FormControl variant="outlined" size="small" sx={{ minWidth: 200 }}>
              <InputLabel id="work-select-label">选择作品</InputLabel>
              <Select
                labelId="work-select-label"
                id="work-select"
                value={selectedWork}
                label="选择作品"
                onChange={(e) => setSelectedWork(e.target.value)}
              >
                <MenuItem value="1">道天玄元录</MenuItem>
                <MenuItem value="2">超能特工</MenuItem>
                <MenuItem value="3">星际迷途</MenuItem>
              </Select>
            </FormControl>
          </Box>
        </Grid>

        <Grid item xs={12} md={4}>
          <Paper elevation={2} sx={{ p: 3, height: '100%' }}>
            <Typography variant="h6" gutterBottom>
              角色列表
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              选择角色查看其人格光谱和对话生成
            </Typography>

            <List sx={{ width: '100%', bgcolor: 'background.paper' }}>
              {characters.map((char) => (
                <ListItem
                  key={char.id}
                  disablePadding
                  secondaryAction={
                    <Stack direction="row" spacing={1}>
                      <IconButton edge="end" aria-label="edit">
                        <EditIcon />
                      </IconButton>
                      <IconButton edge="end" aria-label="delete">
                        <DeleteOutlineIcon />
                      </IconButton>
                    </Stack>
                  }
                >
                  <ListItemButton
                    selected={selectedCharacter === char.id}
                    onClick={() => setSelectedCharacter(char.id)}
                  >
                    <ListItemAvatar>
                      <Avatar>
                        <PersonIcon />
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText
                      primary={char.name}
                      secondary={
                        <Typography
                          sx={{ display: 'inline' }}
                          component="span"
                          variant="body2"
                          color="text.secondary"
                        >
                          {char.role} • {char.work}
                        </Typography>
                      }
                    />
                  </ListItemButton>
                </ListItem>
              ))}
            </List>

            <Button
              variant="contained"
              startIcon={<AddIcon />}
              fullWidth
              sx={{ mt: 2 }}
            >
              创建新角色
            </Button>
          </Paper>
        </Grid>

        <Grid item xs={12} md={8}>
          <Paper elevation={2} sx={{ p: 0 }}>
            {character && (
              <>
                <Tabs
                  value={tabIndex}
                  onChange={handleTabChange}
                  variant="fullWidth"
                  sx={{ borderBottom: 1, borderColor: 'divider' }}
                >
                  <Tab label="人格光谱" />
                  <Tab label="对话生成器" />
                </Tabs>

                <TabPanel value={tabIndex} index={0}>
                  <Typography variant="h6" gutterBottom>
                    {character.name} 的人格光谱
                  </Typography>
                  <Typography variant="body2" color="text.secondary" paragraph>
                    {character.description}
                  </Typography>

                  <Box mb={4}>
                    <Typography variant="subtitle2" gutterBottom>
                      九维度人格分析
                    </Typography>
                    <Stack spacing={2}>
                      {personalityDimensions.map((dim) => (
                        <Box key={dim.id}>
                          <Typography variant="body2" display="flex" justifyContent="space-between">
                            <span>{dim.name}</span>
                            <Tooltip title={dim.description}>
                              <InfoOutlinedIcon fontSize="small" />
                            </Tooltip>
                          </Typography>
                          <Grid container alignItems="center">
                            <Grid item xs={2}>
                              <Typography variant="caption" color="text.secondary">
                                {dim.low}
                              </Typography>
                            </Grid>
                            <Grid item xs={8}>
                              <Slider
                                value={character.personalityTraits[dim.id as keyof typeof character.personalityTraits]}
                                disabled
                                valueLabelDisplay="auto"
                              />
                            </Grid>
                            <Grid item xs={2}>
                              <Typography variant="caption" color="text.secondary" align="right" display="block">
                                {dim.high}
                              </Typography>
                            </Grid>
                          </Grid>
                        </Box>
                      ))}
                    </Stack>
                  </Box>

                  <Divider sx={{ my: 3 }} />

                  <Typography variant="subtitle2" gutterBottom>
                    人格特质分析
                  </Typography>
                  <Typography variant="body2" paragraph>
                    <strong>对话风格:</strong> {character.dialogueStyle}
                  </Typography>
                  <Typography variant="body2">
                    <strong>对话生成公式:</strong> 语言风格 = (原生家庭创伤指数 × {character.traumaFactor}) + (当前压力值 × {character.stressFactor})
                  </Typography>

                  <Box display="flex" justifyContent="flex-end" mt={3}>
                    <Button
                      variant="outlined"
                      startIcon={<EditIcon />}
                    >
                      编辑人格光谱
                    </Button>
                  </Box>
                </TabPanel>

                <TabPanel value={tabIndex} index={1}>
                  <Typography variant="h6" gutterBottom>
                    {character.name} 的对话生成器
                  </Typography>
                  <Typography variant="body2" color="text.secondary" paragraph>
                    基于人格光谱自动生成符合角色特性的对话
                  </Typography>

                  <Grid container spacing={3}>
                    <Grid item xs={12} md={6}>
                      <Typography variant="subtitle2" gutterBottom>
                        对话参数设置
                      </Typography>
                      
                      <Box mb={3}>
                        <TextField
                          fullWidth
                          label="对话场景"
                          variant="outlined"
                          placeholder="例如：战斗场景、情感表白、面对抉择..."
                          margin="normal"
                        />
                      </Box>
                      
                      <Box mb={3}>
                        <Typography gutterBottom variant="body2">
                          原生家庭创伤影响因子: {traumaFactor.toFixed(2)}
                        </Typography>
                        <Slider
                          value={traumaFactor}
                          min={0}
                          max={1}
                          step={0.05}
                          onChange={(_, value) => setTraumaFactor(value as number)}
                          valueLabelDisplay="auto"
                          valueLabelFormat={value => value.toFixed(2)}
                        />
                      </Box>
                      
                      <Box mb={3}>
                        <Typography gutterBottom variant="body2">
                          当前压力值: {stressFactor.toFixed(2)}
                        </Typography>
                        <Slider
                          value={stressFactor}
                          min={0}
                          max={1}
                          step={0.05}
                          onChange={(_, value) => setStressFactor(value as number)}
                          valueLabelDisplay="auto"
                          valueLabelFormat={value => value.toFixed(2)}
                        />
                      </Box>
                      
                      <Box display="flex" justifyContent="space-between">
                        <Button
                          variant="outlined"
                          startIcon={<RestoreIcon />}
                        >
                          重置参数
                        </Button>
                        <Button
                          variant="contained"
                          startIcon={generatingDialogue ? <CircularProgress size={20} /> : <SyncIcon />}
                          onClick={generateDialogue}
                          disabled={generatingDialogue}
                        >
                          生成对话
                        </Button>
                      </Box>
                    </Grid>
                    
                    <Grid item xs={12} md={6}>
                      <Typography variant="subtitle2" gutterBottom>
                        对话示例
                      </Typography>
                      
                      <Stack spacing={2}>
                        {dialogueExamples
                          .filter(d => d.character === selectedCharacter)
                          .map((dialogue, index) => (
                            <Card key={index} variant="outlined">
                              <CardContent>
                                <Typography variant="subtitle2" color="primary" gutterBottom>
                                  场景: {dialogue.context} (压力值: {
                                    dialogue.pressure === "low" ? "低" :
                                    dialogue.pressure === "medium" ? "中" : "高"
                                  })
                                </Typography>
                                <Box 
                                  sx={{ 
                                    display: 'flex', 
                                    p: 2, 
                                    bgcolor: 'background.default',
                                    borderRadius: 1
                                  }}
                                >
                                  <FormatQuoteIcon 
                                    fontSize="large" 
                                    sx={{ 
                                      color: 'text.secondary',
                                      transform: 'rotate(180deg)',
                                      mr: 1
                                    }} 
                                  />
                                  <Typography variant="body2">
                                    {dialogue.dialogue}
                                  </Typography>
                                </Box>
                              </CardContent>
                            </Card>
                          ))
                        }
                      </Stack>
                    </Grid>
                  </Grid>
                </TabPanel>
              </>
            )}
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
}