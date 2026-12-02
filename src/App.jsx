import "./App.css";
import { Routes, Route } from "react-router-dom";
import Navbar from "./components/Navbar";
import Hero from "./components/Hero";
import HowItWorks from "./components/HowItWorks";
import Upload from "./pages/Upload";
import Results from "./pages/Results";
import Checklist from "./pages/Checklist";
import Proposal from "./pages/Proposal";
import Footer from "./Components/Footer";


function Landing() {
  return (
    <>
      <Hero />
      <HowItWorks />
    </>
  );
}

function App() {
  return (
    <>
      <Navbar />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/upload" element={<Upload />} />
        <Route path="/results/:id" element={<Results />} />
        <Route path="/checklist/:id" element={<Checklist />} />
        <Route path="/proposal/:id" element={<Proposal />} />
      </Routes>
    </>
  );
}

export default App;