# Project card template

Store the project’s English and Chinese names, one concrete business outcome, underlying technologies and a functional glyph in [projects.json](../components/projects.json). Use the same card in both product READMEs and choose a localized destination for the image link. Keep both plain-text links in the bilingual text index below the gallery. Fixed image width with GitHub’s native max-width rule lets the images wrap independently on narrow screens.

```html
<a href="docs/projects/project-name/README.md">
  <img src="docs/design/assets/card-01.svg" alt="01 · Project name and Chinese name" width="400">
</a>
```

Cards derive from the renderer. Runtime screenshot files retain their capture captions and scope.
