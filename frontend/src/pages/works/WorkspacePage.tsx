import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAtom } from "jotai";
import { userAtom } from "@/store/authStore";
import {
  Box,
  Container,
  Typography,
  Button,
  Grid,
  Card,
  CardContent,
  CardActions,
  IconButton,
  TextField,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Divider,
  Stack,
  CircularProgress,
} from "@mui/material";
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  MoreVert as MoreVertIcon,
} from "@mui/icons-material";

// 小说类型接口
interface Novel {
  id: string;
  title: string;
  description: string;
  coverUrl?: string;
  createdAt: string;
  updatedAt: string;
}

const WorkspacePage: React.FC = () => {
  const [user] = useAtom(userAtom);
  const navigate = useNavigate();
  const [novels, setNovels] = useState<Novel[]>([]);
  const [loading, setLoading] = useState(true);
  const [openCreateDialog, setOpenCreateDialog] = useState(false);
  const [newNovel, setNewNovel] = useState({ title: "", description: "" });

  // 模拟获取小说列表
  useEffect(() => {
    // 这里应该是从API获取数据
    setTimeout(() => {
      const mockNovels: Novel[] = [
        {
          id: "1",
          title: "星际迷航",
          description: "一部关于太空探索的科幻小说",
          coverUrl: "https://placehold.co/150",
          createdAt: "2023-01-01",
          updatedAt: "2023-01-10",
        },
        {
          id: "2",
          title: "魔法世界",
          description: "一个充满魔法的奇幻世界",
          coverUrl: "https://placehold.co/150",
          createdAt: "2023-02-15",
          updatedAt: "2023-02-20",
        },
      ];
      setNovels(mockNovels);
      setLoading(false);
    }, 1000);
  }, []);

  const handleCreateDialogOpen = () => {
    setOpenCreateDialog(true);
  };

  const handleCreateDialogClose = () => {
    setOpenCreateDialog(false);
    setNewNovel({ title: "", description: "" });
  };

  const handleCreateNovel = () => {
    // 这里应该调用API创建小说
    const mockNewNovel: Novel = {
      id: `${novels.length + 1}`,
      title: newNovel.title,
      description: newNovel.description,
      coverUrl: "https://placehold.co/150",
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    setNovels([...novels, mockNewNovel]);
    handleCreateDialogClose();
  };

  const handleEditNovel = (id: string) => {
    // 导航到编辑页面
    navigate(`/editor/${id}`);
  };

  const handleDeleteNovel = (id: string) => {
    // 这里应该调用API删除小说
    setNovels(novels.filter((novel) => novel.id !== id));
  };

  return (
    <Container maxWidth="lg" sx={{ py: 8 }}>
      <Box sx={{ mb: 6 }}>
        <Typography variant="h4" component="h1" gutterBottom>
          我的工作台
        </Typography>
        <Typography variant="subtitle1" color="text.secondary">
          欢迎回来，{user?.name || "创作者"}！继续您的创作之旅。
        </Typography>
      </Box>

      <Box
        sx={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          mb: 4,
        }}
      >
        <Typography variant="h5" component="h2">
          我的小说
        </Typography>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          onClick={handleCreateDialogOpen}
        >
          创建新小说
        </Button>
      </Box>

      {loading ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
          <CircularProgress />
        </Box>
      ) : (
        <Grid container spacing={3}>
          {novels.map((novel) => (
            <Grid item xs={12} sm={6} md={4} key={novel.id}>
              <Card
                sx={{
                  height: "100%",
                  display: "flex",
                  flexDirection: "column",
                }}
              >
                <Box
                  sx={{
                    position: "relative",
                    pt: "56.25%",
                    overflow: "hidden",
                  }}
                >
                  <Box
                    component="img"
                    src={
                      novel.coverUrl ||
                      "https://placehold.co/300x150?text=No+Cover"
                    }
                    alt={novel.title}
                    sx={{
                      position: "absolute",
                      top: 0,
                      left: 0,
                      width: "100%",
                      height: "100%",
                      objectFit: "cover",
                    }}
                  />
                </Box>
                <CardContent sx={{ flexGrow: 1 }}>
                  <Typography variant="h6" component="h3" gutterBottom>
                    {novel.title}
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    {novel.description}
                  </Typography>
                  <Typography
                    variant="caption"
                    color="text.secondary"
                    sx={{ mt: 2, display: "block" }}
                  >
                    最后更新: {new Date(novel.updatedAt).toLocaleDateString()}
                  </Typography>
                </CardContent>
                <CardActions>
                  <Button
                    size="small"
                    onClick={() => handleEditNovel(novel.id)}
                  >
                    继续创作
                  </Button>
                  <Box sx={{ ml: "auto" }}>
                    <IconButton
                      size="small"
                      onClick={() => handleEditNovel(novel.id)}
                    >
                      <EditIcon fontSize="small" />
                    </IconButton>
                    <IconButton
                      size="small"
                      onClick={() => handleDeleteNovel(novel.id)}
                    >
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </Box>
                </CardActions>
              </Card>
            </Grid>
          ))}

          {novels.length === 0 && (
            <Grid item xs={12}>
              <Box
                sx={{
                  p: 4,
                  textAlign: "center",
                  bgcolor: "background.paper",
                  borderRadius: 2,
                  border: "1px dashed",
                  borderColor: "divider",
                }}
              >
                <Typography variant="h6" gutterBottom>
                  您还没有创建任何小说
                </Typography>
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ mb: 2 }}
                >
                  点击"创建新小说"按钮开始您的创作之旅
                </Typography>
                <Button
                  variant="contained"
                  startIcon={<AddIcon />}
                  onClick={handleCreateDialogOpen}
                >
                  创建新小说
                </Button>
              </Box>
            </Grid>
          )}
        </Grid>
      )}

      {/* 创建新小说对话框 */}
      <Dialog
        open={openCreateDialog}
        onClose={handleCreateDialogClose}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>创建新小说</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            margin="dense"
            label="小说标题"
            fullWidth
            variant="outlined"
            value={newNovel.title}
            onChange={(e) =>
              setNewNovel({ ...newNovel, title: e.target.value })
            }
            sx={{ mb: 2 }}
          />
          <TextField
            margin="dense"
            label="小说简介"
            fullWidth
            multiline
            rows={4}
            variant="outlined"
            value={newNovel.description}
            onChange={(e) =>
              setNewNovel({ ...newNovel, description: e.target.value })
            }
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={handleCreateDialogClose}>取消</Button>
          <Button
            onClick={handleCreateNovel}
            variant="contained"
            disabled={!newNovel.title.trim()}
          >
            创建
          </Button>
        </DialogActions>
      </Dialog>
    </Container>
  );
};

export default WorkspacePage;
