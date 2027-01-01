import { configure } from "@testing-library/react";

// Every check runs at once, and the page then takes several times as long to draw
configure({ asyncUtilTimeout: 5000 });
