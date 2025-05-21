import { useState } from "react";
import {
  Box,
  Typography,
  Button,
  Paper,
  Divider,
  TextField,
  Grid,
  Card,
  CardContent,
  CardActions,
  IconButton,
  Tooltip,
  Stack,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Tabs,
  Tab,
  Alert,
  LinearProgress,
  MenuItem,
  Select,
  FormControl,
  InputLabel,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import StarOutlineIcon from "@mui/icons-material/StarOutline";
import StarIcon from "@mui/icons-material/Star";
import CallSplitIcon from "@mui/icons-material/CallSplit";
import MergeTypeIcon from "@mui/icons-material/MergeType";
import TimelineIcon from "@mui/icons-material/Timeline";
import WorkspacePremiumIcon from "@mui/icons-material/WorkspacePremium";

// 多线缠绕结构数据示例
const plotlines = [
  {
    id: "main1",
    name: "修仙大道争锋",
    type: "main",
    description: "主角在仙门中修炼并逐渐揭露宗门内幕",
    status: "active",
    progress: 68,
    chapters: [1, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24],
    payoffPoints: [7, 16, 24],
    isMainline: true
  },
  {
    id: "sub1",
    name: "师徒隐秘",
    type: "sub",
    description: "师傅身世之谜与主角身世的关联",
    status: "active",
    progress: 45,
    chapters: [2, 5, 8, 13, 17, 20],
    payoffPoints: [13, 20],
    isMainline: false
  },
  {
    id: "sub2",
    name: "神秘遗迹",
    type: "sub",
    description: "远古遗迹探索与背后文明的揭示",
    status: "active",
    progress: 32,
    chapters: [6, 10, 15, 22],
    payoffPoints: [15, 22],
    isMainline: false
  },
  {
    id: "micro1",
    name: "山村奇遇",
    type: "micro",
    description: "主角在凡间山村的奇遇，获得神秘传承",
    status: "completed",
    progress: 100,
    chapters: [3, 11],
    payoffPoints: [11],
    isMainline: false
  }
];

// 付费点设计
const payoffPoints = [
  {
    id: "pp1",
    name: "天元玉符",
    description: "主角发现宗门密藏中的天元玉符，揭开修真界大秘密",
    plotlineId: "main1",
    chapter: 16,
    unlocksContent: "天元玉符使用手册",
    premium: true
  },
  {
    id: "pp2",
    name: "师傅真实身份",
    description: "主角发现师傅曾是叛逃的天界使者",
    plotlineId: "sub1",
    chapter: 13,
    unlocksContent: "师傅身世回忆录",
    premium: false
  },
  {
    id: "pp3",
    name: "远古修真科技",
    description: "遗迹中发现可以改变灵气属性的远古法器",
    plotlineId: "sub2",
    chapter: 15,
    unlocksContent: "法器设计图",
    premium: true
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
      id={`plotline-tabpanel-${index}`}
      aria-labelledby={`plotline-tab-${index}`}
      {...other}
    >
      {value === index && (
        <Box sx={{ pt: 3 }}>
          {children}
        </Box>
      )}
    </div>
  );
}

export default function MultiThreadPage() {
  const [tabIndex, setTabIndex] = useState(0);
  const [selectedLine, setSelectedLine] = useState<string>("main1");
  const [selectedWork, setSelectedWork] = useState<string>("1");

  const handleTabChange = (event: React.SyntheticEvent, newValue: number) => {
    setTabIndex(newValue);
  };

  return (
    <Box>
      <Grid container spacing={3}>
        <Grid item xs={12}>
          <Typography variant="h4" component="h1" gutterBottom>
            多线缠绕结构
            <Tooltip title="多线缠绕结构让您的作品主副线比例达到黄金比例，提高作品的叙事深度和读者黏性">
              <IconButton size="small" sx={{ ml: 1 }}>
                <InfoOutlinedIcon />
              </IconButton>
            </Tooltip>
          </Typography>
          <Typography variant="body1" color="text.secondary" paragraph>
            规划和管理多条交织的叙事线，创造比传统结构更加丰富立体的故事体验。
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

        <Grid item xs={12}>
          <Paper elevation={2} sx={{ p: 0 }}>
            <Tabs
              value={tabIndex}
              onChange={handleTabChange}
              variant="scrollable"
              scrollButtons="auto"
              sx={{ borderBottom: 1, borderColor: 'divider' }}
            >
              <Tab label="线索管理" />
              <Tab label="视觉化" />
              <Tab label="付费点设计" />
            </Tabs>

            <TabPanel value={tabIndex} index={0}>
              <Box sx={{ p: 3 }}>
                <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
                  <Typography variant="h6">
                    叙事线管理
                  </Typography>
                  <Button variant="contained" startIcon={<AddIcon />}>
                    创建新线索
                  </Button>
                </Box>

                <Alert severity="info" sx={{ mb: 3 }}>
                  当前主副线黄金比例 6:4（传统为8:2），可在设置中调整。支线可携带独立付费点，提高变现能力。
                </Alert>

                <Grid container spacing={3}>
                  {plotlines.map((plotline) => (
                    <Grid item xs={12} md={6} lg={4} key={plotline.id}>
                      <Card 
                        variant="outlined" 
                        sx={{ 
                          border: selectedLine === plotline.id 
                            ? '2px solid' 
                            : '1px solid',
                          borderColor: selectedLine === plotline.id 
                            ? 'primary.main' 
                            : 'divider',
                          cursor: 'pointer'
                        }}
                        onClick={() => setSelectedLine(plotline.id)}
                      >
                        <CardContent>
                          <Box display="flex" justifyContent="space-between" alignItems="center">
                            <Typography variant="h6" gutterBottom>
                              {plotline.name}
                              {plotline.isMainline && (
                                <Tooltip title="主线">
                                  <StarIcon fontSize="small" color="primary" sx={{ ml: 1 }} />
                                </Tooltip>
                              )}
                            </Typography>
                            <Typography 
                              variant="caption" 
                              sx={{ 
                                px: 1.5, 
                                py: 0.5, 
                                borderRadius: 1, 
                                bgcolor: plotline.status === 'active' 
                                  ? 'success.light' 
                                  : 'text.disabled',
                                color: 'white'
                              }}
                            >
                              {plotline.status === 'active' ? '进行中' : '已完成'}
                            </Typography>
                          </Box>

                          <Typography variant="body2" color="text.secondary" paragraph>
                            {plotline.description}
                          </Typography>

                          <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                            <Typography variant="body2" mr={1}>
                              进度:
                            </Typography>
                            <LinearProgress 
                              variant="determinate" 
                              value={plotline.progress} 
                              sx={{ flexGrow: 1, mr: 1 }} 
                            />
                            <Typography variant="body2">
                              {plotline.progress}%
                            </Typography>
                          </Box>

                          <Typography variant="body2">
                            章节分布: {plotline.chapters.join(', ')}
                          </Typography>
                          
                          {plotline.payoffPoints.length > 0 && (
                            <Typography variant="body2" sx={{ mt: 1 }}>
                              <WorkspacePremiumIcon 
                                fontSize="small" 
                                color="warning" 
                                sx={{ verticalAlign: 'middle', mr: 0.5 }} 
                              />
                              付费点: 第 {plotline.payoffPoints.join(', ')} 章
                            </Typography>
                          )}
                        </CardContent>
                        <CardActions>
                          <IconButton size="small">
                            <EditIcon fontSize="small" />
                          </IconButton>
                          <IconButton size="small">
                            <DeleteOutlineIcon fontSize="small" />
                          </IconButton>
                          <Box sx={{ ml: 'auto', display: 'flex' }}>
                            <Tooltip title="添加交叉点">
                              <IconButton size="small">
                                <CallSplitIcon fontSize="small" />
                              </IconButton>
                            </Tooltip>
                            <Tooltip title="添加汇合点">
                              <IconButton size="small">
                                <MergeTypeIcon fontSize="small" />
                              </IconButton>
                            </Tooltip>
                          </Box>
                        </CardActions>
                      </Card>
                    </Grid>
                  ))}
                </Grid>
              </Box>
            </TabPanel>

            <TabPanel value={tabIndex} index={1}>
              <Box sx={{ p: 3 }}>
                <Typography variant="h6" gutterBottom>
                  叙事线视觉化图表
                </Typography>
                <Typography variant="body2" color="text.secondary" paragraph>
                  通过可视化方式查看多线结构的交织和发展
                </Typography>

                <Paper 
                  variant="outlined" 
                  sx={{ 
                    p: 3, 
                    minHeight: 400, 
                    display: 'flex',
                    justifyContent: 'center',
                    alignItems: 'center',
                    bgcolor: 'background.default'
                  }}
                >
                  <Box textAlign="center">
                    <TimelineIcon sx={{ fontSize: 60, color: 'text.secondary', mb: 2 }} />
                    <Typography variant="h6" gutterBottom>
                      线索视觉化图表
                    </Typography>
                    <Typography variant="body2" color="text.secondary" paragraph>
                      此区域将展示线索关系和发展的可交互图表
                    </Typography>
                    <Button variant="outlined">加载图表</Button>
                  </Box>
                </Paper>
              </Box>
            </TabPanel>

            <TabPanel value={tabIndex} index={2}>
              <Box sx={{ p: 3 }}>
                <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
                  <Typography variant="h6">
                    付费点设计
                    <Tooltip title="支线必须携带独立付费点，如番外解锁密钥、角色成长故事等">
                      <IconButton size="small">
                        <InfoOutlinedIcon />
                      </IconButton>
                    </Tooltip>
                  </Typography>
                  <Button variant="contained" startIcon={<AddIcon />}>
                    添加付费点
                  </Button>
                </Box>

                <Alert severity="info" sx={{ mb: 3 }}>
                  付费点设计可以增加作品的商业价值。高质量的付费内容可提高读者的购买意愿，建议每条支线至少设置1-2个付费点。
                </Alert>

                <Grid container spacing={3}>
                  {payoffPoints.map(point => (
                    <Grid item xs={12} md={6} key={point.id}>
                      <Card variant="outlined">
                        <CardContent>
                          <Box display="flex" justifyContent="space-between" alignItems="center">
                            <Typography variant="h6">
                              {point.name}
                              {point.premium && (
                                <Tooltip title="高级付费点">
                                  <WorkspacePremiumIcon 
                                    fontSize="small" 
                                    color="warning" 
                                    sx={{ ml: 1, verticalAlign: 'middle' }} 
                                  />
                                </Tooltip>
                              )}
                            </Typography>
                            <Typography variant="body2">
                              第{point.chapter}章
                            </Typography>
                          </Box>

                          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                            {point.description}
                          </Typography>

                          <Box mt={2}>
                            <Typography variant="body2">
                              关联线索: {plotlines.find(line => line.id === point.plotlineId)?.name}
                            </Typography>
                            <Typography variant="body2">
                              解锁内容: {point.unlocksContent}
                            </Typography>
                          </Box>
                        </CardContent>
                        <CardActions>
                          <IconButton size="small">
                            <EditIcon fontSize="small" />
                          </IconButton>
                          <IconButton size="small">
                            <DeleteOutlineIcon fontSize="small" />
                          </IconButton>
                        </CardActions>
                      </Card>
                    </Grid>
                  ))}
                </Grid>
              </Box>
            </TabPanel>
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
}