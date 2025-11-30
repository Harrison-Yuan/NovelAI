import { Mark, mergeAttributes } from '@tiptap/core';
export const CharacterHighlight = Mark.create({
    name: 'characterHighlight',
    addOptions() {
        return {
            HTMLAttributes: {},
        };
    },
    addAttributes() {
        return {
            characterId: {
                default: null,
                parseHTML: element => element.getAttribute('data-character-id'),
                renderHTML: attributes => {
                    if (!attributes.characterId) {
                        return {};
                    }
                    return {
                        'data-character-id': attributes.characterId,
                    };
                },
            },
            characterName: {
                default: null,
                parseHTML: element => element.getAttribute('data-character-name'),
                renderHTML: attributes => {
                    if (!attributes.characterName) {
                        return {};
                    }
                    return {
                        'data-character-name': attributes.characterName,
                    };
                },
            },
        };
    },
    parseHTML() {
        return [
            {
                tag: 'span[data-character-id]',
            },
        ];
    },
    renderHTML({ HTMLAttributes }) {
        return [
            'span',
            mergeAttributes(this.options.HTMLAttributes, HTMLAttributes, {
                class: 'character-highlight',
            }),
            0,
        ];
    },
});
