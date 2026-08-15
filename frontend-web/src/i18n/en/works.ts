// Work management related translations

// Work creation process translations
export const createWork = {
  stepBar: [
    { label: 'Core Creation', sub: 'Inspiration & World' },
    { label: 'Characters & Plot', sub: 'People & Conflicts' },
    { label: 'Execution', sub: 'Chapters & Draft' },
    { label: 'Refinement', sub: 'Logic & Style' },
  ],
  
  step1: {
    title: 'Core Creation',
    subtitle: 'Establish the foundation and build a unique world',
    inspiration: 'Inspiration & Core Concept',
    genre: 'Genre & Theme',
    worldbuilding: 'World Building',
    next: 'Next',
    inspirationDesc: 'Establish the core creative idea, capture inspiration, define the core concepts and values',
    genreDesc: 'Choose suitable genre and form, determine theme and emotional tone',
    worldbuildingDesc: 'Build the world background, settings and rule system for your story',
  },
  
  step2: {
    title: 'Characters & Plot',
    subtitle: 'Create vivid characters and compelling conflicts',
    characters: 'Character Development',
    conflicts: 'Conflict System',
    outline: 'Story Structure',
    prev: 'Previous',
    next: 'Next',
    charactersDesc: 'Create rich, three-dimensional characters with backgrounds, motivations, traits and growth arcs',
    conflictsDesc: 'Build internal and external conflicts, create an engaging system of tensions and suspense',
    outlineDesc: 'Design story structure, plot development trajectory and key turning points',
  },
  
  step3: {
    title: 'Execution',
    subtitle: 'Transform outline into chapters and first draft',
    chapters: 'Chapter Breakdown',
    draft: 'First Draft Writing',
    prev: 'Previous',
    next: 'Next',
    chaptersDesc: 'Break down the outline into specific chapters, determine focus and scene arrangements',
    draftDesc: 'Create the novel draft, transform concept into text',
  },
  
  step4: {
    title: 'Refinement',
    subtitle: 'Perfect details and enhance literary quality',
    logic: 'Logic Validation',
    style: 'Literary Polishing',
    prev: 'Previous',
    finish: 'Complete',
    logicDesc: 'Check story internal logic, ensure plot and character behavior consistency',
    styleDesc: 'Enhance text expression quality, improve literary quality and artistic impact',
  },
  
  quickEntry: {
    done: 'Done',
    configure: 'Configure',
    mock: 'Mock Done',
  },
  
  completion: {
    success: 'Work creation completed!',
  },
};

// Works list page translations
export const worksList = {
  title: 'My Works',
  emptyText: 'No works yet, start creating!',
  createButton: 'Create New Work',
  searchPlaceholder: 'Search work titles',
  filter: {
    all: 'All',
    recent: 'Recently Edited',
    completed: 'Completed',
    ongoing: 'In Progress',
  },
  sort: {
    newest: 'Newest',
    oldest: 'Oldest',
    nameAsc: 'Name A-Z',
    nameDesc: 'Name Z-A',
  },
  card: {
    words: 'Words',
    chapters: 'Chapters',
    lastEdit: 'Last Edit',
  },
};

export default {
  createWork,
  worksList,
}; 