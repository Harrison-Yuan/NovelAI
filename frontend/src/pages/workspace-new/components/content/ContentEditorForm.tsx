import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Card } from "@/components/ui/card";

export type ContentData = {
  id?: number;
  chapterId: number;
  content: string;
  characterIds: number[];
  worldElementIds: number[];
};

type ContentEditorFormProps = {
  isOpen: boolean;
  onClose: () => void;
  onSave: (data: ContentData) => void;
  chapterId: number;
  chapterTitle: string;
  initialData?: ContentData;
};

// 预定义的角色列表（实际应用中应从API获取）
const characters = [
  { id: 1, name: "艾伦·沃克", role: "主角" },
  { id: 2, name: "莉娅·陈", role: "次要角色" },
  { id: 3, name: "马库斯·威尔", role: "反派" },
];

// 预定义的世界元素列表（实际应用中应从API获取）
const worldElements = [
  { id: 1, title: "遗忘之城", category: "地理环境" },
  { id: 2, title: "记忆清除制度", category: "政治体系" },
  { id: 3, title: "记忆猎人组织", category: "组织" },
];

export default function ContentEditorForm({
  isOpen,
  onClose,
  onSave,
  chapterId,
  chapterTitle,
  initialData,
}: ContentEditorFormProps) {
  const [formData, setFormData] = useState<ContentData>(
    initialData || {
      chapterId,
      content: "",
      characterIds: [],
      worldElementIds: [],
    }
  );

  const [selectedCharacters, setSelectedCharacters] = useState<
    Array<{ id: number; name: string }>
  >(
    initialData?.characterIds
      ? characters.filter((char) =>
          initialData.characterIds.includes(char.id)
        )
      : []
  );

  const [selectedWorldElements, setSelectedWorldElements] = useState<
    Array<{ id: number; title: string }>
  >(
    initialData?.worldElementIds
      ? worldElements.filter((elem) =>
          initialData.worldElementIds.includes(elem.id)
        )
      : []
  );

  const handleContentChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setFormData({ ...formData, content: e.target.value });
  };

  const handleAddCharacter = (characterId: string) => {
    const id = parseInt(characterId);
    if (!formData.characterIds.includes(id)) {
      const character = characters.find((c) => c.id === id);
      if (character) {
        setSelectedCharacters([...selectedCharacters, character]);
        setFormData({
          ...formData,
          characterIds: [...formData.characterIds, id],
        });
      }
    }
  };

  const handleRemoveCharacter = (characterId: number) => {
    setSelectedCharacters(
      selectedCharacters.filter((char) => char.id !== characterId)
    );
    setFormData({
      ...formData,
      characterIds: formData.characterIds.filter((id) => id !== characterId),
    });
  };

  const handleAddWorldElement = (elementId: string) => {
    const id = parseInt(elementId);
    if (!formData.worldElementIds.includes(id)) {
      const element = worldElements.find((e) => e.id === id);
      if (element) {
        setSelectedWorldElements([...selectedWorldElements, element]);
        setFormData({
          ...formData,
          worldElementIds: [...formData.worldElementIds, id],
        });
      }
    }
  };

  const handleRemoveWorldElement = (elementId: number) => {
    setSelectedWorldElements(
      selectedWorldElements.filter((elem) => elem.id !== elementId)
    );
    setFormData({
      ...formData,
      worldElementIds: formData.worldElementIds.filter((id) => id !== elementId),
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave(formData);
  };

  const handleGenerateContent = () => {
    // 示例：根据选定角色和元素生成内容
    const characterNames = selectedCharacters.map(char => char.name).join("、");
    const elementNames = selectedWorldElements.map(elem => elem.title).join("、");
    
    const promptText = `根据章节 "${chapterTitle}" 创建小说内容，涉及角色有${characterNames || "无特定角色"}，涉及世界元素有${elementNames || "无特定元素"}`;
    
    // 这里应该调用AI生成API
    console.log("生成内容提示:", promptText);
    
    // 模拟生成内容
    const generatedText = `在${selectedWorldElements[0]?.title || "城市"}的一个阴暗角落，${selectedCharacters[0]?.name || "主角"}注视着远处闪烁的灯光。${selectedCharacters[1]?.name || "同伴"}悄悄靠近，两人交换了一个会意的眼神。\n\n"我们不能再等了，"${selectedCharacters[0]?.name || "主角"}低声说道，"${selectedWorldElements[1]?.title || "制度"}已经开始影响到更多人，我们必须今晚行动。"\n\n夜幕低垂，行动即将开始...`;
    
    setFormData({ ...formData, content: generatedText });
  };

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-[800px] min-h-[600px] flex flex-col bg-gray-800 text-white">
        <DialogHeader>
          <DialogTitle className="text-xl font-bold">
            {chapterTitle} - 内容编辑
          </DialogTitle>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex flex-col flex-grow py-4">
          <div className="grid grid-cols-2 gap-4 mb-4">
            <div className="space-y-3">
              <label className="text-sm font-medium text-gray-300">相关角色</label>
              <div className="flex items-center space-x-2">
                <Select onValueChange={handleAddCharacter}>
                  <SelectTrigger className="bg-gray-700 border-gray-600 text-gray-300 w-full">
                    <SelectValue placeholder="选择角色" />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-700 border-gray-600 text-white">
                    {characters
                      .filter(
                        (char) => !formData.characterIds.includes(char.id)
                      )
                      .map((char) => (
                        <SelectItem key={char.id} value={char.id.toString()}>
                          {char.name} ({char.role})
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </div>

              {selectedCharacters.length > 0 && (
                <div className="flex flex-wrap gap-2 mt-2">
                  {selectedCharacters.map((char) => (
                    <Card key={char.id} className="bg-gray-700 rounded-md border-gray-600 flex items-center p-2">
                      <span className="mr-2 text-sm">{char.name}</span>
                      <button
                        type="button"
                        onClick={() => handleRemoveCharacter(char.id)}
                        className="w-5 h-5 rounded-full bg-gray-600 text-gray-200 flex items-center justify-center text-xs hover:bg-red-700"
                      >
                        ×
                      </button>
                    </Card>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-3">
              <label className="text-sm font-medium text-gray-300">相关世界元素</label>
              <div className="flex items-center space-x-2">
                <Select onValueChange={handleAddWorldElement}>
                  <SelectTrigger className="bg-gray-700 border-gray-600 text-gray-300 w-full">
                    <SelectValue placeholder="选择世界元素" />
                  </SelectTrigger>
                  <SelectContent className="bg-gray-700 border-gray-600 text-white">
                    {worldElements
                      .filter(
                        (elem) => !formData.worldElementIds.includes(elem.id)
                      )
                      .map((elem) => (
                        <SelectItem key={elem.id} value={elem.id.toString()}>
                          {elem.title} ({elem.category})
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </div>

              {selectedWorldElements.length > 0 && (
                <div className="flex flex-wrap gap-2 mt-2">
                  {selectedWorldElements.map((elem) => (
                    <Card key={elem.id} className="bg-gray-700 rounded-md border-gray-600 flex items-center p-2">
                      <span className="mr-2 text-sm">{elem.title}</span>
                      <button
                        type="button"
                        onClick={() => handleRemoveWorldElement(elem.id)}
                        className="w-5 h-5 rounded-full bg-gray-600 text-gray-200 flex items-center justify-center text-xs hover:bg-red-700"
                      >
                        ×
                      </button>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex-grow flex flex-col space-y-2">
            <label htmlFor="content" className="text-sm font-medium text-gray-300">
              章节内容
            </label>
            <div className="relative flex-grow flex flex-col">
              <Textarea
                id="content"
                value={formData.content}
                onChange={handleContentChange}
                placeholder="在这里输入或使用AI生成章节内容..."
                className="flex-grow resize-none bg-gray-700 border-gray-600 text-white min-h-[320px]"
              />
              <Button
                type="button"
                className="absolute right-2 bottom-2 bg-purple-600 hover:bg-purple-700 text-white font-medium"
                onClick={handleGenerateContent}
              >
                AI生成内容
              </Button>
            </div>
          </div>

          <DialogFooter className="mt-4">
            <Button 
              type="button" 
              variant="outline" 
              onClick={onClose}
              className="bg-gray-700 border-gray-600 text-white hover:bg-gray-600"
            >
              取消
            </Button>
            <Button 
              type="submit"
              className="bg-indigo-600 text-white hover:bg-indigo-700"
            >
              保存
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}