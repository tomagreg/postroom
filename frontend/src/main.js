import { createApp } from 'vue'
import '@fontsource/nunito/400.css'
import '@fontsource/nunito/600.css'
import '@fontsource/nunito/700.css'
import '@fontsource/nunito/800.css'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/600.css'
import 'material-symbols/rounded.css'
import './styles/app.css'
import App from './App.vue'
import { router } from './router.js'

createApp(App).use(router).mount('#app')
