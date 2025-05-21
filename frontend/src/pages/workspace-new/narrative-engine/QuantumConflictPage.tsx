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
  Slider,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  IconButton,
  Tooltip,
  Stack
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import LoopIcon from "@mui/icons-material/Loop";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";

// 量子冲突模型示例数据
const conflictTemplates = [
  {
    id: "t1",
    name: "三幕五爆点",
    stages: [
      { name: "Setup", conflictLevel: 0.3, description: "设置冲突基础" },
      { name: "Trigger", eventType: "意外介入", description: "触发事件" },
      { name: "Escalation", conflictCoefficient: 1.7, description: "冲突升级" },
      { name: "False Resolution", dropPercent: 40, description: "虚假解决" },
      { name: "True Climax", payoffFactor: 2.1, description: "真实高潮" }
    ]
  },
  {
    id: "t2",
    name: "微冲突螺旋",
    stages: [
      { name: "微型冲突", conflictLevel: 0.2, description: "每800字一次小冲突" },
      { name: "冲突叠加", eventType: "递增", description: "冲突不断累积" },
      { name: "失控点", conflictCoefficient: 1.5, description: "超出角色控制范围" },
      { name: "反转点", dropPercent: 30, description: "出乎读者意料的转向" },
      { name: "冲突解析", payoffFactor: 1.8, description: "系统性解决问题" }
    ]
  }
];

// 用户的量子冲突模型
const userConflictModels = [
  {
    id: "m1",
    name: "仙侠修真冲突模式",
    template: "三幕五爆点",
    workTitle: "道天玄元录",
    customization: {
      conflictFrequency: 800,
      mainConflictRatio: 0.6,
      emotionalSpectrum: {
        excitement: 15,
        pain: 8,
        suspense: 22
      }
    }
  },
  {
    id: "m2",
    name: "都市异能战斗模式",
    template: "微冲突螺旋",
    workTitle: "超能特工",
    customization: {
      conflictFrequency: 1000,
      mainConflictRatio: 0.7,
      emotionalSpectrum: {
        excitement: 20,
        pain: 5,
        suspense: 15
      }
    }
  }
];

export default function QuantumConflictPage() {
  const [selectedConflict, setSelectedConflict] = useState<string | null>(null);
  const [emotionalValues, setEmotionalValues] = useState({
    excitement: 15,
    pain: 8,
    suspense: 22
  });
  const [conflictFrequency, setConflictFrequency] = useState<number>(800);
  const [mainSubRatio, setMainSubRatio] = useState<number>(60);

  const handleEmotionalChange = (type: string, value: number) => {
    setEmotionalValues(prev => ({
      ...prev,
      [type]: value
    }));
  };

  return (
    <Box>
      <Grid container spacing={3}>
        <Grid item xs={12}>
          <Typography variant="h4" component="h1" gutterBottom>
            量子冲突模型
            <Tooltip title="量子冲突模型让您每800字添加一次微型冲突，创造更紧凑的叙事节奏">
              <IconButton size="small" sx={{ ml: 1 }}>
                <InfoOutlinedIcon />
              </IconButton>
            </Tooltip>
          </Typography>
          <Typography variant="body1" color="text.secondary" paragraph>
            采用「三幕五爆点」结构创建精确的情节冲突，让您的作品紧凑、生动，不断推动情节发展。
          </Typography>
        </Grid>

        {/* 模板区域 */}
        <Grid item xs={12} lg={4}>
          <Paper elevation={2} sx={{ p: 3, height: '100%' }}>
            <Typography variant="h6" gutterBottom>
              模型模板
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              选择预设模板快速开始，或创建自定义的冲突模型
            </Typography>

            <Stack spacing={2} mt={2}>
              {conflictTemplates.map(template => (
                <Card 
                  key={template.id}
                  variant="outlined"
                  sx={{ 
                    cursor: 'pointer',
                    borderColor: selectedConflict === template.id ? 'primary.main' : 'divider',
                    bgcolor: selectedConflict === template.id ? 'primary.50' : 'background.paper'
                  }}
                  onClick={() => setSelectedConflict(template.id)}
                >
                  <CardContent>
                    <Typography variant="h6">{template.name}</Typography>
                    <Box sx={{ mt: 1 }}>
                      {template.stages.map((stage, index) => (
                        <Typography key={index} variant="body2" color="text.secondary">
                          • {stage.name}: {stage.description}
                        </Typography>
                      ))}
                    </Box>
                  </CardContent>
                  <CardActions>
                    <Button size="small" startIcon={<ContentCopyIcon />}>
                      使用此模板
                    </Button>
                  </CardActions>
                </Card>
              ))}

              <Button 
                variant="outlined" 
                startIcon={<AddIcon />} 
                sx={{ mt: 2 }}
              >
                创建新模板
              </Button>
            </Stack>
          </Paper>
        </Grid>

        {/* 我的冲突模型 */}
        <Grid item xs={12} lg={8}>
          <Paper elevation={2} sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              我的冲突模型
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              您已创建的冲突模型将应用于特定的作品
            </Typography>

            <Grid container spacing={3} mt={1}>
              {userConflictModels.map(model => (
                <Grid item xs={12} md={6} key={model.id}>
                  <Card variant="outlined">
                    <CardContent>
                      <Typography variant="h6">{model.name}</Typography>
                      <Typography variant="body2" color="text.secondary">
                        作品: {model.workTitle}
                      </Typography>
                      <Typography variant="body2" color="text.secondary">
                        模板: {model.template}
                      </Typography>
                      
                      <Box mt={2}>
                        <Typography variant="body2">
                          冲突频率: 每{model.customization.conflictFrequency}字
                        </Typography>
                        <Typography variant="body2">
                          主副线比例: {model.customization.mainConflictRatio * 100}% : {(1 - model.customization.mainConflictRatio) * 100}%
                        </Typography>
                      </Box>

                      <Box mt={2}>
                        <Typography variant="caption" color="text.secondary">
                          情绪流量阀
                        </Typography>
                        <Grid container spacing={1}>
                          <Grid item xs={4}>
                            <Typography variant="caption" align="center" display="block">
                              爽感: {model.customization.emotionalSpectrum.excitement}%
                            </Typography>
                          </Grid>
                          <Grid item xs={4}>
                            <Typography variant="caption" align="center" display="block">
                              虐感: {model.customization.emotionalSpectrum.pain}%
                            </Typography>
                          </Grid>
                          <Grid item xs={4}>
                            <Typography variant="caption" align="center" display="block">
                              悬疑: {model.customization.emotionalSpectrum.suspense}%
                            </Typography>
                          </Grid>
                        </Grid>
                      </Box>
                    </CardContent>
                    <CardActions>
                      <IconButton size="small">
                        <EditIcon fontSize="small" />
                      </IconButton>
                      <IconButton size="small">
                        <DeleteOutlineIcon fontSize="small" />
                      </IconButton>
                      <Button 
                        size="small" 
                        startIcon={<LoopIcon />}
                        sx={{ ml: 'auto' }}
                      >
                        应用
                      </Button>
                    </CardActions>
                  </Card>
                </Grid>
              ))}

              <Grid item xs={12} md={6}>
                <Card 
                  variant="outlined" 
                  sx={{ 
                    height: '100%', 
                    display: 'flex', 
                    flexDirection: 'column',
                    justifyContent: 'center',
                    alignItems: 'center',
                    p: 3,
                    border: '1px dashed',
                    borderColor: 'divider'
                  }}
                >
                  <AddIcon color="action" sx={{ fontSize: 40, mb: 2, opacity: 0.7 }} />
                  <Typography variant="body1" color="text.secondary" gutterBottom>
                    创建新的冲突模型
                  </Typography>
                  <Button variant="contained" startIcon={<AddIcon />}>
                    创建模型
                  </Button>
                </Card>
              </Grid>
            </Grid>
          </Paper>

          {/* 冲突参数调节 */}
          <Paper elevation={2} sx={{ p: 3, mt: 3 }}>
            <Typography variant="h6" gutterBottom>
              冲突参数调节
            </Typography>
            <Typography variant="body2" color="text.secondary" paragraph>
              根据作品需求微调冲突参数，实现最佳读者体验
            </Typography>

            <Grid container spacing={4}>
              <Grid item xs={12} md={6}>
                <Box mb={3}>
                  <Typography gutterBottom>冲突频率 (字数)</Typography>
                  <Slider
                    value={conflictFrequency}
                    min={400}
                    max={2000}
                    step={100}
                    marks={[
                      { value: 400, label: '400' },
                      { value: 800, label: '800' },
                      { value: 1200, label: '1200' },
                      { value: 2000, label: '2000' },
                    ]}
                    valueLabelDisplay="auto"
                    onChange={(_, value) => setConflictFrequency(value as number)}
                  />
                  <Typography variant="caption" color="text.secondary">
                    推荐值: 800字 (2025标准)，传统值: 1200字
                  </Typography>
                </Box>

                <Box>
                  <Typography gutterBottom>主副线黄金比例</Typography>
                  <Slider
                    value={mainSubRatio}
                    min={10}
                    max={90}
                    step={5}
                    marks={[
                      { value: 20, label: '20:80' },
                      { value: 60, label: '60:40' },
                      { value: 80, label: '80:20' },
                    ]}
                    valueLabelDisplay="auto"
                    valueLabelFormat={value => `${value}:${100-value}`}
                    onChange={(_, value) => setMainSubRatio(value as number)}
                  />
                  <Typography variant="caption" color="text.secondary">
                    推荐值: 60:40 (2025标准)，传统值: 80:20
                  </Typography>
                </Box>
              </Grid>

              <Grid item xs={12} md={6}>
                <Typography gutterBottom>情绪流量阀设置</Typography>

                <Box mb={2}>
                  <Typography variant="body2">
                    爽感密度: {emotionalValues.excitement}%
                    <Tooltip title="转换间隔：≤2章" arrow placement="right">
                      <IconButton size="small">
                        <InfoOutlinedIcon fontSize="inherit" />
                      </IconButton>
                    </Tooltip>
                  </Typography>
                  <Slider
                    value={emotionalValues.excitement}
                    min={0}
                    max={30}
                    valueLabelDisplay="auto"
                    onChange={(_, value) => handleEmotionalChange('excitement', value as number)}
                  />
                </Box>

                <Box mb={2}>
                  <Typography variant="body2">
                    虐感密度: {emotionalValues.pain}%
                    <Tooltip title="转换间隔：≥5章" arrow placement="right">
                      <IconButton size="small">
                        <InfoOutlinedIcon fontSize="inherit" />
                      </IconButton>
                    </Tooltip>
                  </Typography>
                  <Slider
                    value={emotionalValues.pain}
                    min={0}
                    max={30}
                    valueLabelDisplay="auto"
                    onChange={(_, value) => handleEmotionalChange('pain', value as number)}
                  />
                </Box>

                <Box>
                  <Typography variant="body2">
                    悬疑密度: {emotionalValues.suspense}%
                    <Tooltip title="实时波动" arrow placement="right">
                      <IconButton size="small">
                        <InfoOutlinedIcon fontSize="inherit" />
                      </IconButton>
                    </Tooltip>
                  </Typography>
                  <Slider
                    value={emotionalValues.suspense}
                    min={0}
                    max={30}
                    valueLabelDisplay="auto"
                    onChange={(_, value) => handleEmotionalChange('suspense', value as number)}
                  />
                </Box>
              </Grid>
            </Grid>

            <Box mt={3} display="flex" justifyContent="flex-end">
              <Button variant="outlined" sx={{ mr: 2 }}>
                重置
              </Button>
              <Button variant="contained">
                应用到当前作品
              </Button>
            </Box>
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
}