import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Card } from "@/components/ui/card";

export type ChapterOutlineData = {
  id?: number;
  title: string;
  summary: string;
  parentOutlineId: number;
  characterIds: number[];
  worldElementIds: number[];
};

type ChapterOutlineFormProps = {
  isOpen: boolean;
  onClose: () => void;
  onSave: (data: ChapterOutlineData) => void;
  parentOutlineId: number;
  parentOutlineTitle: string;
  initialData?: ChapterOutlineData;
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

export default function ChapterOutlineForm({
  isOpen,
  onClose,
  onSave,
  parentOutlineId,
  parentOutlineTitle,
  initialData,
}: ChapterOutlineFormProps) {
  const [formData, setFormData] = useState<ChapterOutlineData>(
    initialData || {
      title: "",
      summary: "",
      parentOutlineId,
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

  const handleInputChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>
  ) => {
    const { name, value } = e.target;
    setFormData({ ...formData, [name]: value });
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

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-[600px] bg-gray-800 text-white">
        <DialogHeader>
          <DialogTitle className="text-xl font-bold">
            {initialData ? "编辑章节大纲" : "创建章节大纲"}
          </DialogTitle>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-5 py-4">
          <div className="space-y-2">
            <label htmlFor="parent" className="text-sm font-medium text-gray-300">
              所属部分
            </label>
            <Input
              id="parent"
              value={parentOutlineTitle}
              disabled
              className="bg-gray-700 border-gray-600 text-gray-300"
            />
          </div>

          <div className="space-y-2">
            <label htmlFor="title" className="text-sm font-medium text-gray-300">
              章节标题
            </label>
            <Input
              id="title"
              name="title"
              value={formData.title}
              onChange={handleInputChange}
              placeholder="输入章节标题"
              required
              className="bg-gray-700 border-gray-600 text-white"
            />
          </div>

          <div className="space-y-2">
            <label htmlFor="summary" className="text-sm font-medium text-gray-300">
              章节摘要
            </label>
            <Textarea
              id="summary"
              name="summary"
              value={formData.summary}
              onChange={handleInputChange}
              placeholder="简要描述本章主要内容..."
              rows={4}
              required
              className="bg-gray-700 border-gray-600 text-white"
            />
          </div>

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

          <DialogFooter className="pt-2">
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