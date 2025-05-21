import { useState } from "react";
import {
  Box,
  Typography,
  Button,
  Paper,
  Grid,
  Card,
  CardContent,
  IconButton,
  Tooltip,
  TextField,
  Slider,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Chip,
  Stack,
  Divider,
  Alert,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  LinearProgress
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import EditIcon from "@mui/icons-material/Edit";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import SaveIcon from "@mui/icons-material/Save";
import AnalyticsIcon from "@mui/icons-material/Analytics";
import SentimentSatisfiedAltIcon from "@mui/icons-material/SentimentSatisfiedAlt";
import SentimentVeryDissatisfiedIcon from "@mui/icons-material/SentimentVeryDissatisfied";
import PsychologyIcon from "@mui/icons-material/Psychology";
import VisibilityIcon from "@mui/icons-material/Visibility";
import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";

// 情绪流量阀标准数据
const emotionStandards = [
  {
    type: "爽感",
    icon: <SentimentSatisfiedAltIcon />,
    color: "#4caf50",
    threshold: 15,
    interval: "≤2章",
    description: "角色成功、获得能力、克服障碍时的满足感",
  },
  {
    type: "虐感",
    icon: <SentimentVeryDissatisfiedIcon />,
    color: "#f44336",
    threshold: 8,
    interval: "≥5章",
    description: "角色遭受挫折、失去重要之物、陷入绝境时的痛苦情绪",
  },
  {
    type: "悬疑",
    icon: <PsychologyIcon />,
    color: "#9c27b0",
    threshold: 22,
    interval: "实时波动",
    description: "谜团、预示、未解信息引发的读者好奇与紧张感",
  },
];

// 章节情绪分析示例
const chapterEmotions = [
  {
    chapterNumber: 1,
    title: "玄元入门",
    emotions: {
      excitement: 20,
      pain: 5,
      suspense: 15,
    },
    keyEmotionPoints: [
      { position: "开篇", emotion: "悬疑", description: "主角发现神秘石碑" },
      { position: "中段", emotion: "爽感", description: "主角被授予入门资格" },
      { position: "结尾", emotion: "悬疑", description: "暗示主角身世之谜" },
    ],
  },
  {
    chapterNumber: 2,
    title: "灵气初醒",
    emotions: {
      excitement: 25,
      pain: 0,
      suspense: 10,
    },
    keyEmotionPoints: [
      { position: "开篇", emotion: "爽感", description: "初次运行灵气" },
      { position: "中段", emotion: "爽感", description: "突破瓶颈" },
      { position: "结尾", emotion: "爽感", description: "获得宗门认可" },
    ],
  },
  {
    chapterNumber: 3,
    title: "宗门试炼",
    emotions: {
      excitement: 15,
      pain: 10,
      suspense: 25,
    },
    keyEmotionPoints: [
      { position: "开篇", emotion: "悬疑", description: "试炼规则公布" },
      { position: "中段", emotion: "虐感", description: "遭遇围攻重伤" },
      { position: "结尾", emotion: "爽感", description: "绝境反击" },
    ],
  },
  {
    chapterNumber: 4,
    title: "师门隐秘",
    emotions: {
      excitement: 5,
      pain: 5,
      suspense: 40,
    },
    keyEmotionPoints: [
      { position: "开篇", emotion: "悬疑", description: "发现师傅秘密藏书" },
      { position: "中段", emotion: "悬疑", description: "破解古籍密码" },
      { position: "结尾", emotion: "悬疑", description: "揭露惊人内幕" },
    ],
  },
];

// 情绪模板
const emotionTemplates = [
  {
    id: "t1",
    name: "修真进阶模板",
    description: "适合修真小说的情绪分配，爽感与悬疑并重",
    values: {
      excitement: 18,
      pain: 5,
      suspense: 25,
    }
  },
  {
    id: "t2",
    name: "玄幻征战模板",
    description: "强调战斗和征服的爽感，辅以适度挫折",
    values: {
      excitement: 25,
      pain: 10,
      suspense: 15,
    }
  },
  {
    id: "t3",
    name: "悬疑探险模板",
    description: "高悬疑感，渐进式爽感释放",
    values: {
      excitement: 12,
      pain: 8,
      suspense: 35,
    }
  }
];

export default function EmotionalValvePage() {
  const [currentValues, setCurrentValues] = useState({
    excitement: 15,
    pain: 8,
    suspense: 22,
  });
  const [selectedWork, setSelectedWork] = useState<string>("1");
  const [selectedTemplate, setSelectedTemplate] = useState<string>("");

  const handleEmotionChange = (type: string, value: number) => {
    setCurrentValues({
      ...currentValues,
      [type]: value,
    });
  };

  const applyTemplate = (templateId: string) => {
    const template = emotionTemplates.find(t => t.id === templateId);
    if (template) {
      setCurrentValues(template.values);
      setSelectedTemplate(templateId);
    }
  };

  return (
    <Box>
      <Grid container spacing={3}>
        <Grid item xs={12}>
          <Typography variant="h4" component="h1" gutterBottom>
            情绪流量阀
            <Tooltip title="情绪流量阀系统帮助您精确控制小说中的情绪变化节奏，创造最佳阅读体验">
              <IconButton size="small" sx={{ ml: 1 }}>
                <InfoOutlinedIcon />
              </IconButton>
            </Tooltip>
          </Typography>
          <Typography variant="body1" color="text.secondary" paragraph>
            精确控制爽感、虐感和悬疑等情绪的分布与转换，使读者体验更加丰富和平衡。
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

        {/* 情绪标准表 */}
        <Grid item xs={12}>
          <Paper elevation={2} sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              2025网文情绪标准
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              根据读者心理研究确定的最佳情绪分配标准
            </Typography>

            <TableContainer>
              <Table sx={{ minWidth: 650 }}>
                <TableHead>
                  <TableRow>
                    <TableCell>情绪类型</TableCell>
                    <TableCell align="center">标准密度阈值</TableCell>
                    <TableCell align="center">转换间隔</TableCell>
                    <TableCell>情绪说明</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {emotionStandards.map((row) => (
                    <TableRow key={row.type}>
                      <TableCell component="th" scope="row">
                        <Box sx={{ display: 'flex', alignItems: 'center' }}>
                          <Box sx={{ color: row.color, mr: 1 }}>{row.icon}</Box>
                          {row.type}
                        </Box>
                      </TableCell>
                      <TableCell align="center">{row.threshold}%</TableCell>
                      <TableCell align="center">{row.interval}</TableCell>
                      <TableCell>{row.description}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </Grid>

        <Grid item xs={12} md={6}>
          <Paper elevation={2} sx={{ p: 3, height: '100%' }}>
            <Typography variant="h6" gutterBottom>
              情绪流量调节器
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              调整作品的情绪分配比例，实现最佳读者体验
            </Typography>

            <Alert severity="info" sx={{ mb: 3 }}>
              2025标准建议您合理分配三种核心情绪，避免单一情绪过度集中。选择模板或手动调整下方滑块。
            </Alert>

            <Box mb={4}>
              <Typography gutterBottom>
                情绪模板
              </Typography>
              <Stack direction="row" spacing={2}>
                {emotionTemplates.map(template => (
                  <Chip
                    key={template.id}
                    label={template.name}
                    onClick={() => applyTemplate(template.id)}
                    variant={selectedTemplate === template.id ? "filled" : "outlined"}
                    color={selectedTemplate === template.id ? "primary" : "default"}
                    sx={{ cursor: 'pointer' }}
                  />
                ))}
              </Stack>
            </Box>

            <Box mb={3}>
              <Typography gutterBottom display="flex" alignItems="center">
                <SentimentSatisfiedAltIcon sx={{ color: '#4caf50', mr: 1 }} />
                爽感密度: {currentValues.excitement}%
                <Tooltip title="转换间隔：≤2章，过高可能导致读者麻木" placement="right">
                  <IconButton size="small">
                    <InfoOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </Typography>
              <Slider
                value={currentValues.excitement}
                onChange={(_, value) => handleEmotionChange('excitement', value as number)}
                min={0}
                max={40}
                marks={[
                  { value: 0, label: '0%' },
                  { value: 15, label: '15%' },
                  { value: 40, label: '40%' },
                ]}
              />
            </Box>

            <Box mb={3}>
              <Typography gutterBottom display="flex" alignItems="center">
                <SentimentVeryDissatisfiedIcon sx={{ color: '#f44336', mr: 1 }} />
                虐感密度: {currentValues.pain}%
                <Tooltip title="转换间隔：≥5章，过高可能导致读者流失" placement="right">
                  <IconButton size="small">
                    <InfoOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </Typography>
              <Slider
                value={currentValues.pain}
                onChange={(_, value) => handleEmotionChange('pain', value as number)}
                min={0}
                max={30}
                marks={[
                  { value: 0, label: '0%' },
                  { value: 8, label: '8%' },
                  { value: 30, label: '30%' },
                ]}
              />
            </Box>

            <Box mb={3}>
              <Typography gutterBottom display="flex" alignItems="center">
                <PsychologyIcon sx={{ color: '#9c27b0', mr: 1 }} />
                悬疑密度: {currentValues.suspense}%
                <Tooltip title="实时波动，建议保持一定基础水平" placement="right">
                  <IconButton size="small">
                    <InfoOutlinedIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              </Typography>
              <Slider
                value={currentValues.suspense}
                onChange={(_, value) => handleEmotionChange('suspense', value as number)}
                min={0}
                max={50}
                marks={[
                  { value: 0, label: '0%' },
                  { value: 22, label: '22%' },
                  { value: 50, label: '50%' },
                ]}
              />
            </Box>
            
            <Box mt={4} display="flex" justifyContent="flex-end">
              <Button
                variant="contained"
                color="primary"
                startIcon={<SaveIcon />}
              >
                保存设置
              </Button>
            </Box>
          </Paper>
        </Grid>

        <Grid item xs={12} md={6}>
          <Paper elevation={2} sx={{ p: 3, height: '100%' }}>
            <Typography variant="h6" gutterBottom>
              章节情绪分布分析
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              查看已创建章节的情绪分布情况，调整未来章节的情绪规划
            </Typography>

            <Stack spacing={3}>
              {chapterEmotions.map((chapter) => (
                <Card key={chapter.chapterNumber} variant="outlined">
                  <CardContent>
                    <Box display="flex" justifyContent="space-between" alignItems="center" mb={1}>
                      <Typography variant="subtitle1">
                        第{chapter.chapterNumber}章: {chapter.title}
                      </Typography>
                      <Stack direction="row" spacing={1}>
                        <Tooltip title="查看章节">
                          <IconButton size="small">
                            <VisibilityIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="优化章节情绪">
                          <IconButton size="small">
                            <AutoAwesomeIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </Stack>
                    </Box>

                    <Stack spacing={1} mb={2}>
                      <Box>
                        <Typography variant="body2" gutterBottom display="flex" alignItems="center">
                          <SentimentSatisfiedAltIcon fontSize="small" sx={{ color: '#4caf50', mr: 0.5 }} />
                          爽感
                        </Typography>
                        <LinearProgress 
                          variant="determinate" 
                          value={chapter.emotions.excitement} 
                          sx={{ height: 8, borderRadius: 5, bgcolor: 'grey.300' }} 
                          color="success"
                        />
                        <Typography variant="caption" align="right" display="block">
                          {chapter.emotions.excitement}%
                        </Typography>
                      </Box>
                      
                      <Box>
                        <Typography variant="body2" gutterBottom display="flex" alignItems="center">
                          <SentimentVeryDissatisfiedIcon fontSize="small" sx={{ color: '#f44336', mr: 0.5 }} />
                          虐感
                        </Typography>
                        <LinearProgress 
                          variant="determinate" 
                          value={chapter.emotions.pain} 
                          sx={{ height: 8, borderRadius: 5, bgcolor: 'grey.300' }} 
                          color="error"
                        />
                        <Typography variant="caption" align="right" display="block">
                          {chapter.emotions.pain}%
                        </Typography>
                      </Box>
                      
                      <Box>
                        <Typography variant="body2" gutterBottom display="flex" alignItems="center">
                          <PsychologyIcon fontSize="small" sx={{ color: '#9c27b0', mr: 0.5 }} />
                          悬疑
                        </Typography>
                        <LinearProgress 
                          variant="determinate" 
                          value={chapter.emotions.suspense} 
                          sx={{ height: 8, borderRadius: 5, bgcolor: 'grey.300' }} 
                          color="secondary"
                        />
                        <Typography variant="caption" align="right" display="block">
                          {chapter.emotions.suspense}%
                        </Typography>
                      </Box>
                    </Stack>

                    <Divider sx={{ my: 1 }} />
                    
                    <Typography variant="body2" color="text.secondary" gutterBottom>
                      情绪高潮点:
                    </Typography>
                    
                    <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                      {chapter.keyEmotionPoints.map((point, index) => (
                        <Chip
                          key={index}
                          size="small"
                          label={`${point.position}: ${point.description}`}
                          color={
                            point.emotion === "爽感" ? "success" :
                            point.emotion === "虐感" ? "error" : "secondary"
                          }
                          variant="outlined"
                        />
                      ))}
                    </Stack>
                  </CardContent>
                </Card>
              ))}

              <Box display="flex" justifyContent="center" mt={2}>
                <Button 
                  variant="outlined" 
                  startIcon={<AnalyticsIcon />}
                >
                  查看完整情绪分析报告
                </Button>
              </Box>
            </Stack>
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
}